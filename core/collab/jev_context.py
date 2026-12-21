"""
AngelHeart 插件 - Jev 决策上下文注入（ADR-0001）

Jev 决策后端（core/jev_decider.py）本身**不动**：判定逻辑、阈值、配置一律
保持原样。这里只在传输边界给发给判断提供商的 state 末尾追加一段决策上下文——
state 是决策模型拿到全部输入的地方，也是唯一不碰判定逻辑就能加输入的口子。

每轮决策的上下文用 contextvar 传递：同一进程内多个会话会并发判定，
挂在客户端实例上的普通属性会串台，contextvar 天然按任务隔离。

传输层已改走 AstrBot 原生判断层（context.decision）：本模块的 client 仍从
宿主判断层取答案，只是多追加一段 state；宿主的判断层由插件的 context 传入。
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Iterator

from ..jev_decider import JevDecider
from ..jev_transport import JevClient

#: 本轮决策上下文（记忆要点 / 情感状态），按任务隔离
_DECISION_CONTEXT: ContextVar[str] = ContextVar(
    "angelheart_decision_context", default=""
)


def current_decision_context() -> str:
    """取本轮决策上下文（没有就是空串）。"""
    try:
        return _DECISION_CONTEXT.get() or ""
    except Exception:  # noqa: BLE001
        return ""


@contextmanager
def decision_context_scope(text: str = "") -> Iterator[None]:
    """在本轮决策期间挂上决策上下文。"""
    token = _DECISION_CONTEXT.set(str(text or ""))
    try:
        yield
    finally:
        _DECISION_CONTEXT.reset(token)


class DecisionContextJevClient(JevClient):
    """给发给判断提供商的 state 追加一段决策上下文。

    只在有上下文时追加：上下文为空时 state 与协作开启前逐字一致。
    """

    async def evaluate(
        self,
        cfg: Any,
        state: str,
        questions: Dict[str, Any],
    ) -> Dict[str, Any]:
        context = current_decision_context().strip()
        if context:
            state = f"{state}\n\n[Decision context]\n{context}"
        return await super().evaluate(cfg, state, questions)


class DecisionContextJevDecider(JevDecider):
    """Jev 决策器 + 决策上下文（不改判定逻辑、阈值与配置）。"""

    def __init__(self, context=None):
        # context 透传给传输层：判断层由宿主的 context.decision 提供，
        # 不传的话 Jev 路径永远拿不到判断提供商（会退化成「未配置」）。
        super().__init__(context)
        self.client = DecisionContextJevClient(context)
