"""reply-judge 服务的实现：本地即时判定「这条消息是否值得回应」。

设计取舍
--------
秘书模型（``Secretary`` / ``LLMAnalyzer``）是本插件真正的决策者，但它只在
防抖放行后、对**已经入账**的那批消息做决策。别的插件在同一时刻发起的询问
面对的是一条**还没入账**的消息，既没有事件对象，也没有对应的决策切片。

因此本服务走**本地信号**路线，不调用任何模型：

1. 拒绝信号（用户明说「别烦我」这类话）→ 不接话；
2. 连续自说自话的疲劳轮次 → 收敛；
3. 精力低于本会话下限 → 不接话；
4. 私聊 → 默认回应；
5. 文本点名到本会话昵称 → 必须回应；
6. 群聊未被点名 → 沿用本会话最近一次真实决策（新鲜度窗口内）；
7. 其它情况没有把握 → 返回空字典，让调用方回退到自己的判断。

所有判断只读本地状态（对话账本、精力、最近决策），不写任何状态，
不产生模型调用，也不占用事件循环；单次调用在毫秒级完成。
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from astrbot.api import logger

from ..service_protocol import ReplyVerdict
from .jev_air import at_targets, refusal_signals, trailing_assistant_rounds

__all__ = ["ReplyJudgeServiceImpl", "provide_reply_judge_service"]

# 最近一次决策的可用新鲜度窗口（秒）。超过这个时间的决策不再代表当下。
DECISION_FRESHNESS_SECONDS = 600

# 判定疲劳所需的连续自说自话轮次（与读空气的 _FATIGUE_LEVELS 对齐：3 轮起为 moderate）。
FATIGUE_ROUNDS = 3

# 读最近多少条对话用于信号判定。
CONTEXT_WINDOW = 12


class ReplyJudgeServiceImpl:
    """``reply-judge`` 服务的实现类。

    注意：这里**不能**继承 ``ReplyJudgeService``（Protocol）——宿主要求
    实现类提供自己的方法实现，继承协议会让 ``provide()`` 校验失败。
    """

    def __init__(self, plugin: Any) -> None:
        self._plugin = plugin

    # ------------------------------------------------------------------
    # 会话定位
    # ------------------------------------------------------------------

    def _resolve_chat_id(self, group_id: str, is_group: bool) -> str:
        """把调用方给的群 ID 解析成本插件使用的 chat_id（unified_msg_origin）。

        本插件内部按 ``<平台>:GroupMessage:<群号>`` 登记会话，调用方只拿得到
        群号，所以这里按「来源登记」反查；查不到就退回用群号本身当 key
        （读不到状态只会让判定缺少依据，不会报错）。
        """
        raw = str(group_id or "").strip()
        if not raw:
            return ""
        if not is_group:
            return raw
        sources = getattr(self._plugin, "chat_sources", None)
        if sources is None:
            return raw
        try:
            entries = sources.list_sources()
        except Exception:  # noqa: BLE001
            return raw
        suffix = ":" + raw
        for entry in entries or []:
            chat_id = str(entry.get("chat_id") or "")
            if not chat_id.endswith(suffix):
                continue
            kind = str(entry.get("kind") or "")
            if kind and kind != "group":
                continue
            return chat_id
        return raw

    def _recent_dialogue(self, chat_id: str) -> List[Dict[str, Any]]:
        """读本会话最近的对话（只读账本）。"""
        if not chat_id:
            return []
        ledger = getattr(
            getattr(self._plugin, "angel_context", None), "conversation_ledger", None
        )
        if ledger is None:
            return []
        try:
            messages = ledger.get_formal_context(chat_id)
        except Exception:  # noqa: BLE001
            return []
        return list(messages or [])[-CONTEXT_WINDOW:]

    def _alias(self, chat_id: str) -> str:
        """本会话的昵称（点名判定用）。"""
        manager = getattr(self._plugin, "config_manager", None)
        if manager is None or not chat_id:
            return ""
        try:
            view = manager.for_chat(chat_id)
        except Exception:  # noqa: BLE001
            return ""
        return str(getattr(view, "alias", "") or "").strip()

    def _energy_floor(self, chat_id: str) -> Optional[float]:
        """本会话的精力下限；读不到时返回 None（不参与判定）。"""
        manager = getattr(self._plugin, "config_manager", None)
        if manager is None or not chat_id:
            return None
        try:
            view = manager.for_chat(chat_id)
        except Exception:  # noqa: BLE001
            return None
        value = getattr(view, "min_energy", None)
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _current_energy(self, chat_id: str) -> Optional[float]:
        """本会话当前精力；读不到时返回 None。"""
        context = getattr(self._plugin, "angel_context", None)
        manager = getattr(context, "debounce_manager", None)
        if manager is None or not chat_id:
            return None
        try:
            return float(manager.get_chat_energy(chat_id))
        except Exception:  # noqa: BLE001
            return None

    def _last_decision(self, chat_id: str) -> Optional[Dict[str, Any]]:
        """本会话最近一次真实决策；过期或没有时返回 None。"""
        store = getattr(self._plugin, "last_decisions", None)
        if store is None or not chat_id:
            return None
        try:
            entry = store.get(chat_id)
        except Exception:  # noqa: BLE001
            return None
        if not entry:
            return None
        decided_at = float(entry.get("decided_at") or 0)
        if decided_at and (time.time() - decided_at) > DECISION_FRESHNESS_SECONDS:
            return None
        return entry

    # ------------------------------------------------------------------
    # 服务方法
    # ------------------------------------------------------------------

    async def judge_reply(
        self,
        *,
        group_id: str,
        user_id: str,
        message: str,
        is_group: bool,
    ) -> ReplyVerdict:
        """判断这条消息是否值得 Bot 回应（只读、零模型调用）。"""
        try:
            chat_id = self._resolve_chat_id(group_id, is_group)
            history = self._recent_dialogue(chat_id)
            candidate: Dict[str, Any] = {
                "role": "user",
                "content": str(message or ""),
                "timestamp": time.time(),
            }
            if user_id:
                candidate["sender_name"] = str(user_id)

            # 1. 用户明确拒绝 —— 最高优先级
            refusals = refusal_signals([candidate], history)
            if refusals:
                return {
                    "should_reply": False,
                    "reply_strategy": "用户明确拒绝",
                    "reason": f"检测到拒绝信号：{'、'.join(refusals[:3])}",
                    "confidence": 0.8,
                }

            # 2. 连续自说自话的疲劳
            rounds = trailing_assistant_rounds(history)
            if rounds >= FATIGUE_ROUNDS:
                return {
                    "should_reply": False,
                    "reply_strategy": "自说自话疲劳",
                    "reason": f"已连续自说自话 {rounds} 轮，先收敛",
                    "confidence": 0.6,
                }

            # 3. 精力低于本会话下限
            floor = self._energy_floor(chat_id)
            energy = self._current_energy(chat_id)
            if floor is not None and energy is not None and energy < floor:
                return {
                    "should_reply": False,
                    "reply_strategy": "精力不足",
                    "reason": f"当前精力 {energy:.1f} 低于下限 {floor:.1f}",
                    "confidence": 0.7,
                }

            # 4. 私聊默认回应
            if not is_group:
                return {
                    "should_reply": True,
                    "reply_strategy": "私聊默认回应",
                    "reason": "私聊消息默认回应",
                    "confidence": 0.9,
                }

            # 5. 文本点名到本会话昵称 —— 必须回应
            alias = self._alias(chat_id)
            targets = at_targets(candidate)
            if alias and alias in targets:
                return {
                    "should_reply": True,
                    "reply_target": alias,
                    "reply_strategy": "点名回应",
                    "reason": f"消息点名到 {alias}",
                    "confidence": 1.0,
                }

            # 6. 群聊未被点名：沿用本会话最近一次真实决策
            entry = self._last_decision(chat_id)
            if entry is not None:
                strategy = str(entry.get("summary") or "").strip()
                return {
                    "should_reply": bool(entry.get("should_reply", False)),
                    "reply_strategy": strategy or "沿用本会话最近一次决策",
                    "reason": "群聊未被点名，沿用本会话最近一次决策",
                    "confidence": 0.5,
                }

            # 7. 没有把握 —— 不给结论，调用方回退到自己的判断
            return {}
        except Exception as e:  # noqa: BLE001
            logger.warning(f"reply-judge: 判定失败（已降级为无结论）: {e}")
            return {}


def provide_reply_judge_service(plugin: Any, service: Any = None) -> bool:
    """把 reply-judge 服务注册到宿主的服务注册表。

    返回 True 表示注册成功。老宿主没有插件服务能力，或注册过程出错时返回
    False —— 对外服务是旁路能力，不能因为它把插件启动整条链路带崩。

    service 省略时从 plugin.context.service 取。
    """
    try:
        if service is None:
            service = getattr(getattr(plugin, "context", None), "service", None)
        if service is None or not hasattr(service, "provide"):
            logger.info("AngelHeart: 当前宿主不支持插件服务，跳过 reply-judge 注册")
            return False

        from ..service_protocol import ReplyJudgeService

        service.provide((ReplyJudgeService, ReplyJudgeServiceImpl(plugin)))
        logger.info("AngelHeart: 已提供插件服务 reply-judge（是否接话只读判定）")
        return True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"AngelHeart: 注册插件服务失败（不影响插件运行）: {e}")
        return False
