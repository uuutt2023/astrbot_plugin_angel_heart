"""
AngelHeart 插件 - 秘书角色 (Secretary)
负责定时分析缓存内容，决定是否回复。
"""

import asyncio
from typing import Dict, List

from ..core.jev_decider import (
    REPLY_MODE_SAMPLE,
    build_decision,
    decide_should_reply,
)
from ..core.collab.decision_context import DecisionContextProvider, build_query
from ..core.collab.jev_context import (
    DecisionContextJevDecider,
    decision_context_scope,
)
from ..core.jev_images import (
    MODE_CAPTION,
    MODE_IGNORE,
    describe_mode,
    prepare_messages_for_jev,
    resolve_image_mode,
    split_by_mode,
)
from ..core.llm_analyzer import LLMAnalyzer
from ..models.analysis_result import SecretaryDecision
from ..core.angel_heart_status import AngelHeartStatus
from astrbot.api.event import AstrMessageEvent

from astrbot.api import logger


def _round_prob(value):
    """单个概率取 3 位小数；缺失值原样返回（不炸）。"""
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return value


def _round_probs(probabilities) -> dict:
    """日志里的概率保留 3 位小数。

    上游给的是模型原始浮点（例如 0.11508464306322369），尾巴全是浮点噪声，
    概率的有效精度只有 2~3 位小数；日志按原样打印既难读也会误导。
    """
    if not isinstance(probabilities, dict):
        return {}
    out = {}
    for key, value in probabilities.items():
        try:
            out[key] = round(float(value), 3)
        except (TypeError, ValueError):
            out[key] = value
    return out


class Secretary:
    """
    秘书角色 - 专注的分析与决策员
    """

    def __init__(self, config_manager, context, angel_context):
        """
        初始化秘书角色。

        Args:
            config_manager: 配置管理器实例。
            context: 插件上下文对象。
            angel_context: AngelHeart全局上下文实例。
        """
        self._config_manager = config_manager
        self.context = context
        self.angel_context = angel_context
        # -- 核心组件 --
        # 初始化 LLMAnalyzer：模型名由配置管理器统一提供，不在此处抄写
        self.llm_analyzer = LLMAnalyzer(context, self.config_manager)
        # 秘书请求也记入同一条请求摘要队列，靠 source 与助理区分
        self.llm_analyzer.request_ring = getattr(angel_context, "request_ring", None)
        # Jev 决策器：仅在决策方式为 jev / hybrid 时真正发起请求。
        # 用带决策上下文的子类：Jev 的判定逻辑、阈值与配置一律不动，
        # 只在传输边界给 state 追加一段摘要（ADR-0001）。
        # context 提供宿主的判断层（context.decision），Jev 的地址与 Key
        # 都在宿主的「模型提供商 → 判断」里，插件不持有连接信息。
        self.jev_decider = DecisionContextJevDecider(context)
        # 协作上下文消费者：只读记忆层与情感插件的摘要，本插件不存这些数据
        self.decision_context_provider = DecisionContextProvider(self.config_manager)

    async def handle_message_by_state(self, event: AstrMessageEvent) -> SecretaryDecision:
        """
        秘书职责：防抖激活后，重建上下文并决策。

        群聊现行模型：
        - 离场 / 在场
        - 助理防抖 / 秘书防抖（扣押实现）
        - must_reply 由防抖账本在放行时挂到事件上
        """
        chat_id = event.unified_msg_origin
        current_status = self.angel_context.get_chat_status(chat_id)
        must_reply = self.angel_context.debounce_manager.get_must_reply(event)
        debounce_kind = self.angel_context.debounce_manager.get_debounce_kind(event)
        logger.debug(
            f"AngelHeart[{chat_id}]: 秘书处理激活事件 "
            f"(状态: {current_status.value}, kind={debounce_kind or 'unknown'}, must_reply={must_reply})"
        )

        # 激活后确保在场
        if not self.angel_context.is_present(chat_id):
            await self.angel_context.status_transition_manager.transition_to_status(
                chat_id, AngelHeartStatus.OBSERVATION, "防抖激活，确保在场"
            )

        boundary_message_id = self.angel_context.debounce_manager.get_end_message_id(event)
        if not boundary_message_id:
            boundary_message_id = str(
                getattr(getattr(event, "message_obj", None), "message_id", "") or ""
            )
        historical_context, recent_dialogue, boundary_ts = (
            self.angel_context.conversation_ledger.get_context_snapshot(
                chat_id, boundary_message_id
            )
        )
        if not recent_dialogue:
            logger.debug(f"AngelHeart[{chat_id}]: 无新消息需要分析。")
            return SecretaryDecision(
                should_reply=False, reply_strategy="无新消息", topic="未知",
                entities=[], facts=[], keywords=[]
            )

        # 钉死秘书判断点：主脑 rewrite 必须用同一份切片，禁止组请求时再全量扩窗
        try:
            if hasattr(event, "set_extra"):
                event.set_extra(
                    "angelheart_decision_context",
                    {
                        "historical_context": historical_context,
                        "recent_dialogue": recent_dialogue,
                        "boundary_ts": boundary_ts,
                        "boundary_message_id": boundary_message_id,
                    },
                )
        except Exception as e:
            logger.warning(f"AngelHeart[{chat_id}]: 固化决策上下文失败: {e}")

        # 点名/唤醒在防抖放行时已把 must_reply 置为 True：这一轮必须回复，
        # 秘书分析无权改变门闩结果，不必再请求一次分析模型。
        if must_reply:
            logger.debug(
                f"AngelHeart[{chat_id}]: must_reply 已定，跳过秘书分析。"
            )
            return SecretaryDecision(
                should_reply=True,
                reply_strategy="必须回应",
                topic="未知",
            )

        decision = await self.perform_analysis(
            recent_dialogue, historical_context, chat_id, event=event
        )

        return decision

    async def perform_analysis(
        self,
        recent_dialogue: List[Dict],
        db_history: List[Dict],
        chat_id: str,
        event: AstrMessageEvent | None = None,
    ) -> SecretaryDecision:
        """
        秘书职责：分析缓存内容并做出决策。
        此函数只负责调用分析器，不再关心缓存和历史记录的剪枝。

        决策方式由「秘书决策方式」决定：
        - llm：轻量秘书模型产出完整决策（默认，行为不变）。
        - jev：只用 Jev 决策模型，按类型化答案装配决策。
        - hybrid：先用 Jev 做廉价门控，通过后才调用秘书模型产出策略。

        Args:
            recent_dialogue (List[Dict]): 剪枝后的新消息列表。
            db_history (List[Dict]): 数据库中的历史记录。
            chat_id (str): 会话ID。
            event: 当前激活事件；用于排除本轮 work_id。

        Returns:
            SecretaryDecision: 分析后得出的决策对象。
        """
        logger.debug(f"AngelHeart[{chat_id}]: 秘书开始调用分析模型...")

        try:
            work_ledger_text = ""
            try:
                current_work_id = ""
                if event is not None and hasattr(event, "get_extra"):
                    current_work_id = str(event.get_extra("angelheart_work_id", "") or "")
                work_ledger_text = self.angel_context.work_ledger.format_for_secretary(
                    chat_id, current_work_id=current_work_id
                )
            except Exception:
                work_ledger_text = ""

            # 协作上下文摘要（记忆要点 + 情感状态）：只加输入，不改判定逻辑。
            # 拉不到就是空串，提示词与协作开启前完全一致。
            decision_context = await self._collect_decision_context(
                chat_id, event, recent_dialogue
            )

            backend = self.config_manager.decision_backend
            jev_ready = self.config_manager.jev_decision_enabled
            gate_confidence = 0.0
            if backend in ("jev", "hybrid") and jev_ready:
                if backend == "jev":
                    decision = await self._decide_by_jev(
                        recent_dialogue,
                        db_history,
                        chat_id,
                        work_ledger_text,
                        decision_context,
                    )
                    if decision is not None:
                        return decision
                    # 没配置判断提供商：整条 Jev 路径不可用，回落秘书模型
                else:
                    # hybrid：Jev 先做廉价门控，没通过就不必再花钱调秘书模型
                    gate, gate_confidence = await self._jev_gate(
                        recent_dialogue,
                        db_history,
                        chat_id,
                        work_ledger_text,
                        decision_context,
                    )
                    if gate is not None:
                        return gate

            # 调用分析器进行决策，传递结构化的上下文
            decision = await self.llm_analyzer.analyze_and_decide(
                historical_context=db_history,
                recent_dialogue=recent_dialogue,
                chat_id=chat_id,
                work_ledger_text=work_ledger_text,
                decision_context=decision_context,
            )

            # hybrid 模式：最终决策由秘书模型给出，但「该不该开口」的把握来自 Jev，
            # 把这个把握带上，字数提醒才能按置信度缩放。
            if gate_confidence and decision.confidence <= 0:
                decision.confidence = gate_confidence

            return decision

        except asyncio.TimeoutError as e:
            return self._handle_analysis_error(e, "秘书处理过程(超时)", chat_id)
        except Exception as e:
            return self._handle_analysis_error(e, "秘书处理过程", chat_id)

    async def _collect_decision_context(
        self,
        chat_id: str,
        event: AstrMessageEvent | None,
        recent_dialogue: List[Dict],
    ) -> str:
        """拉取协作上下文摘要（记忆要点 + 情感状态）。

        协作层没开、服务没注册或调用失败时都返回空字符串：调用方据此整段
        省略，决策提示词与协作开启前逐字一致。
        """
        provider = self.decision_context_provider
        if provider is None:
            return ""
        try:
            return await provider.collect(
                event=event, query=build_query(recent_dialogue)
            )
        except Exception as e:
            logger.debug(
                f"AngelHeart[{chat_id}]: 协作上下文拉取失败，本轮按无上下文处理: {e}"
            )
            return ""

    async def _jev_prepare_messages(
        self,
        chat_id: str,
        recent_dialogue: List[Dict],
        db_history: List[Dict],
    ) -> tuple:
        """按图片模式预处理交给 Jev 的消息。

        Returns:
            tuple: (当前消息, 历史消息, 是否跳过判定)。
        """
        cfg = self.config_manager.jev_decision
        mode = resolve_image_mode(cfg)
        if mode == MODE_IGNORE:
            recent, skip = split_by_mode(recent_dialogue, mode)
            history, _ = split_by_mode(db_history, mode)
            if skip:
                logger.info(
                    f"AngelHeart[{chat_id}]: 当前消息只有图片，已按配置忽视图片判断"
                )
            return (
                await prepare_messages_for_jev(recent, mode),
                await prepare_messages_for_jev(history, mode),
                skip,
            )

        if mode == MODE_CAPTION:
            captioner = self._jev_captioner(chat_id)
            logger.info(
                f"AngelHeart[{chat_id}]: 图片处理模式={describe_mode(mode)}"
            )
            return (
                await prepare_messages_for_jev(recent_dialogue, mode, captioner),
                await prepare_messages_for_jev(db_history, mode, captioner),
                False,
            )

        return list(recent_dialogue or []), list(db_history or []), False

    def _jev_captioner(self, chat_id: str):
        """构造图片转述回调：优先用账本已有转述，否则调插件配置的图片理解模型。"""

        async def captioner(msg: Dict) -> str:
            ledger = getattr(self.angel_context, "conversation_ledger", None)
            if ledger is None:
                return ""
            provider_id = str(
                getattr(self.config_manager, "image_caption_provider_id", "") or ""
            ).strip()
            return await ledger.caption_message_images(
                chat_id, msg, provider_id, self.context
            )

        return captioner

    def _image_only_decision(self, chat_id: str) -> SecretaryDecision:
        """纯图片消息且已配置忽视：直接判定不回复。"""
        logger.info(f"AngelHeart[{chat_id}]: 纯图片消息，本轮不回复")
        return SecretaryDecision(
            should_reply=False,
            reply_strategy="图片消息（已忽视）",
            topic="未知",
            entities=[],
            facts=[],
            keywords=[],
        )

    async def _decide_by_jev(
        self,
        recent_dialogue: List[Dict],
        db_history: List[Dict],
        chat_id: str,
        work_ledger_text: str,
        decision_context: str = "",
    ) -> SecretaryDecision | None:
        """只用 Jev 决策模型产出决策（不调用轻量秘书模型）。

        返回 None 表示整条 Jev 路径不可用（宿主没有判断提供商），
        调用方据此回落到秘书模型。
        """
        cfg = self.config_manager.jev_decision
        alias = self._alias_for(chat_id)
        recent, history, skip = await self._jev_prepare_messages(
            chat_id, recent_dialogue, db_history
        )
        if skip:
            return self._image_only_decision(chat_id)
        with decision_context_scope(decision_context):
            raw = await self.jev_decider.decide(
                cfg,
                recent,
                historical_context=history,
                alias=alias,
                work_ledger_text=work_ledger_text,
            )
        if not raw.get("ok"):
            if raw.get("unconfigured"):
                # 宿主没有可用的判断提供商：与旧版「没填网关地址」等价，
                # 整条 Jev 路径不可用，回落秘书模型而不是直接不回复。
                logger.warning(
                    f"AngelHeart[{chat_id}]: {raw.get('error')}；本轮回落到秘书模型"
                )
                return None
            # Jev 不可用属于可预期的运行状况，只告警降级，不打异常栈
            logger.warning(f"AngelHeart[{chat_id}]: Jev 决策失败：{raw.get('error')}；本轮不回复")
            return SecretaryDecision(
                should_reply=False, reply_strategy="Jev 决策失败", topic="未知",
                entities=[], facts=[], keywords=[]
            )

        cm = self.config_manager.for_chat(chat_id) if chat_id else self.config_manager
        decision = build_decision(
            raw,
            recent_dialogue,
            cfg,
            reply_even_not_questioned=bool(cm.reply_even_not_questioned),
        )
        logger.info(
            f"AngelHeart[{chat_id}]: Jev 决策完成 | 回复={decision.should_reply} "
            f"策略={decision.reply_strategy} 概率={_round_probs(raw.get('probabilities'))}"
        )
        return decision

    async def _jev_gate(
        self,
        recent_dialogue: List[Dict],
        db_history: List[Dict],
        chat_id: str,
        work_ledger_text: str,
        decision_context: str = "",
    ) -> tuple[SecretaryDecision | None, float]:
        """hybrid 模式的廉价门控：Jev 认为没戏就不必再调秘书模型。

        Returns:
            tuple: (决策, 门控概率)。决策为 None 表示放行（继续走秘书模型）；
            门控概率用于让后续的发言程度跟着 Jev 的把握走。
        """
        cfg = self.config_manager.jev_decision
        recent, history, skip = await self._jev_prepare_messages(
            chat_id, recent_dialogue, db_history
        )
        if skip:
            return self._image_only_decision(chat_id), 0.0
        with decision_context_scope(decision_context):
            raw = await self.jev_decider.decide(
                cfg,
                recent,
                historical_context=history,
                alias=self._alias_for(chat_id),
                work_ledger_text=work_ledger_text,
            )
        if not raw.get("ok"):
            # 门控本身失败不阻断主流程：放行给秘书模型判断
            logger.warning(
                f"AngelHeart[{chat_id}]: Jev 门控失败，放行给秘书模型：{raw.get('error')}"
            )
            return None, 0.0

        probabilities = raw.get("probabilities") or {}
        p_reply = probabilities.get("should_reply")
        threshold = _float(cfg.get("reply_threshold"), 0.6)
        mode = str(cfg.get("reply_mode") or REPLY_MODE_SAMPLE).strip() or REPLY_MODE_SAMPLE
        passed, draw = decide_should_reply(p_reply, threshold, mode)
        confidence = float(p_reply) if p_reply is not None else 0.0
        if passed:
            logger.debug(
                f"AngelHeart[{chat_id}]: Jev 门控放行（概率 {_round_prob(p_reply)}"
                f"，抽样 {round(draw, 4)}）"
            )
            return None, confidence

        logger.info(
            f"AngelHeart[{chat_id}]: Jev 门控未通过（概率 {_round_prob(p_reply)}，"
            f"方式 {mode}），本轮不回复"
        )
        return (
            SecretaryDecision(
                should_reply=False,
                reply_strategy="继续观察",
                topic="未知",
                entities=[],
                facts=[],
                keywords=[],
                confidence=confidence,
            ),
            0.0,
        )

    def _alias_for(self, chat_id: str) -> str:
        """取当前会话生效的昵称（按群模板覆盖，未绑定回退全局）。"""
        try:
            cm = self.config_manager.for_chat(chat_id) if chat_id else self.config_manager
            return str(cm.alias or "AngelHeart")
        except Exception:  # noqa: BLE001
            return "AngelHeart"

    async def close(self) -> None:
        """释放底层资源（当前只有 Jev 决策客户端；判断层由宿主管理）。"""
        try:
            await self.jev_decider.close()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"AngelHeart: 关闭 Jev 决策器失败：{e}")

    @property
    def config_manager(self):
        return self._config_manager

    @config_manager.setter
    def config_manager(self, value):
        self._config_manager = value
        # 协作上下文消费者跟着换配置来源，避免继续读旧配置
        self.decision_context_provider = DecisionContextProvider(value)

    def _handle_analysis_error(self, error: Exception, context: str, chat_id: str) -> SecretaryDecision:
        """
        统一处理分析错误

        Args:
            error (Exception): 捕获到的异常
            context (str): 错误发生的上下文描述
            chat_id (str): 会话ID

        Returns:
            SecretaryDecision: 表示分析失败的决策对象
        """
        logger.error(
            f"AngelHeart[{chat_id}]: {context}出错: {error}", exc_info=True
        )
        # 返回一个默认的不参与决策
        return SecretaryDecision(
            should_reply=False, reply_strategy=f"{context}失败", topic="未知",
            entities=[], facts=[], keywords=[]
        )


def _float(value, default: float) -> float:
    """宽松取浮点数，异常回退默认值。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
