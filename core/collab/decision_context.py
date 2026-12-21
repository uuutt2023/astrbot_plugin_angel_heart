"""
AngelHeart 插件 - 协作上下文消费（ADR-0001）

职责边界：本插件只**读**记忆层与情感插件提供的上下文摘要，供决策层
（秘书判断 / Jev 决策）在判断「要不要接话」时参考；不存储记忆与情感，
也不把记忆原文注入任何提示词。

取数走契约的「拉取」通道：AH 的接话判断发生在 event_message_type 阶段，
早于 on_llm_request，那时事件总线上还没有人推送，只能主动向注册表里的
服务查询。没有登记对应服务时契约返回空上下文，这里必须能接受空结果并
保持原有行为（摘要为空 → 提示词与协作开启前逐字一致）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from astrbot.api import logger

try:
    from ...collab.memory_collab import (
        collect_emotion_context,
        collect_memory_context,
    )
except ImportError:  # pragma: no cover - 契约副本缺失时退化为「无协作」
    collect_emotion_context = None
    collect_memory_context = None

from ..utils.content_utils import convert_content_to_string

#: 单次决策最多带几条记忆要点
MEMORY_ITEMS = 3
#: 单条记忆要点的字数上限
MEMORY_ITEM_CHARS = 240
#: 情感摘要的字数上限
EMOTION_CHARS = 200
#: 整段决策上下文的字数上限（超标时从最后一条记忆开始削）
MAX_CONTEXT_CHARS = 600
#: 记忆条目的最小保留字数（再短就整条丢掉）
MIN_LINE_CHARS = 40
#: 召回查询词的长度上限
QUERY_MAX_CHARS = 120


def build_query(recent_dialogue: Optional[List[Dict]]) -> str:
    """用最新一条消息正文当召回查询词（没有正文就空串）。"""
    for msg in reversed(list(recent_dialogue or [])):
        if not isinstance(msg, dict):
            continue
        try:
            text = convert_content_to_string(msg.get("content"))
        except Exception:  # noqa: BLE001
            continue
        if text:
            return text[:QUERY_MAX_CHARS]
    return ""


def _clip_lines(digest: str, per_item_chars: int) -> List[str]:
    """把记忆摘要拆成条目并逐条限长。"""
    lines: List[str] = []
    for raw in str(digest or "").splitlines():
        text = " ".join(raw.split())
        if not text:
            continue
        if len(text) > per_item_chars:
            text = text[: per_item_chars - 1] + "…"
        lines.append(text)
        if len(lines) >= MEMORY_ITEMS:
            break
    return lines


def _assemble(memory_lines: List[str], emotion_text: str) -> str:
    """把记忆条目与情感摘要拼成一段 XML 风格的决策上下文。"""
    parts = ["<决策上下文>"]
    if memory_lines:
        parts.append("<可用记忆>\n" + "\n".join(memory_lines) + "\n</可用记忆>")
    if emotion_text:
        parts.append("<当前情感>\n" + emotion_text + "\n</当前情感>")
    parts.append("</决策上下文>")
    return "\n".join(parts)


def build_decision_context(memory_digest: str = "", emotion_digest: str = "") -> str:
    """把两段摘要拼成一段结构化文本。

    两段都为空时返回空字符串：调用方据此整段省略，提示词保持原样。
    总长度守住上限：超预算时从最后一条记忆开始削（越靠后的越不重要），
    削到下限还放不下就整条丢掉；情感摘要始终保留。
    """
    emotion_text = " ".join(str(emotion_digest or "").split())
    if len(emotion_text) > EMOTION_CHARS:
        emotion_text = emotion_text[: EMOTION_CHARS - 1] + "…"

    lines = _clip_lines(memory_digest, MEMORY_ITEM_CHARS)
    if not lines and not emotion_text:
        return ""

    while lines:
        text = _assemble(lines, emotion_text)
        if len(text) <= MAX_CONTEXT_CHARS:
            return text
        overflow = len(text) - MAX_CONTEXT_CHARS
        # 从最后一条开始削：越靠后的记忆越不重要
        tail = len(lines) - 1
        keep = len(lines[tail]) - overflow - 1
        if keep >= MIN_LINE_CHARS:
            lines[tail] = lines[tail][:keep] + "…"
        else:
            lines.pop()

    text = _assemble([], emotion_text)
    if len(text) > MAX_CONTEXT_CHARS:  # pragma: no cover - 情感摘要有 200 字上限，兜底
        text = text[:MAX_CONTEXT_CHARS]
    return text


def _read_flag(config_manager: Any, key: str, default: bool = True) -> bool:
    """读协作开关：兼容 ConfigManager、原始 dict 与 None。"""
    if config_manager is None:
        return default
    try:
        if isinstance(config_manager, dict):
            group = config_manager.get("collab")
            if isinstance(group, dict) and key in group:
                return bool(group[key])
            return bool(config_manager.get(key, default))
        value = getattr(config_manager, f"collab_{key}", None)
        if value is not None:
            return bool(value)
        group = getattr(config_manager, "collab", None)
        if isinstance(group, dict):
            return bool(group.get(key, default))
        return default
    except Exception:  # noqa: BLE001
        return default


class DecisionContextProvider:
    """把记忆层与情感插件的上下文收成一段结构化摘要。

    本插件不拥有这些数据：一切内容都来自协作注册表里的服务句柄，
    服务没注册或调用失败时返回空摘要，决策主流程不受影响。
    """

    def __init__(self, config_manager: Any = None):
        self._config_manager = config_manager

    # -- 开关 -------------------------------------------------------------

    def enabled(self) -> bool:
        """协作总开关（collab.enabled），默认开启。"""
        return _read_flag(self._config_manager, "enabled")

    def decision_context_enabled(self) -> bool:
        """决策层开关（collab.decision_context），默认开启。"""
        return _read_flag(self._config_manager, "decision_context")

    # -- 取数 -------------------------------------------------------------

    async def collect(
        self,
        event: Any = None,
        query: str = "",
        scope: str = "",
        persona_id: str = "",
    ) -> str:
        """拉取记忆与情感摘要，拼成一段结构化文本。

        没有可用上下文时返回空字符串；调用方据此整段省略，保证提示词
        与协作开启前完全一致。任何异常都在此吞掉：记忆服务故障不能影响
        接话决策。
        """
        if not (self.enabled() and self.decision_context_enabled()):
            return ""

        memory_digest = ""
        emotion_digest = ""

        try:
            if collect_memory_context is not None:
                memory_ctx = await collect_memory_context(
                    event=event,
                    query=query,
                    scope=scope,
                    persona_id=persona_id,
                    k=MEMORY_ITEMS,
                )
                digest = getattr(memory_ctx, "digest", None)
                if callable(digest):
                    memory_digest = digest(
                        max_items=MEMORY_ITEMS, max_chars=MEMORY_ITEM_CHARS
                    )
        except Exception as e:  # noqa: BLE001
            logger.debug(f"AngelHeart: 协作记忆拉取失败，本轮按无记忆处理：{type(e).__name__}")
            memory_digest = ""

        try:
            if collect_emotion_context is not None:
                emotion_ctx = await collect_emotion_context(event=event)
                digest = getattr(emotion_ctx, "digest", None)
                if callable(digest):
                    emotion_digest = digest(max_chars=EMOTION_CHARS)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"AngelHeart: 协作情感拉取失败，本轮按无情感处理：{type(e).__name__}")
            emotion_digest = ""

        return build_decision_context(memory_digest, emotion_digest)
