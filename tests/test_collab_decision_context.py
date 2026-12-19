"""
钉死协作上下文消费（ADR-0001）。

覆盖：
- 没有注册记忆 / 情感服务时返回空串，不抛异常；
- 有服务时返回结构化摘要（记忆要点 + 情感状态），只带摘要不带原文；
- 服务异常时静默降级为空串；
- collab.enabled / collab.decision_context 关闭时返回空串；
- 摘要总长度有上限；
- 决策提示词：摘要为空时逐字不变，有摘要时整段追加；
- 秘书链路与 Jev 决策链路都能拿到摘要。
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from astrbot_plugin_angel_heart.collab.memory_collab import (
    EmotionContext,
    MemoryFragment,
    get_collab,
)
from astrbot_plugin_angel_heart.core.collab import decision_context as dc
from astrbot_plugin_angel_heart.core.collab.decision_context import (
    MAX_CONTEXT_CHARS,
    DecisionContextProvider,
    build_query,
)


@pytest.fixture(autouse=True)
def reset_collab_registry():
    """每个用例前后清空协作注册表，避免用例之间串数据。"""
    get_collab().reset()
    yield
    get_collab().reset()


class FakeMemoryService:
    """假的记忆服务：召回固定几条记忆，或直接抛异常。"""

    def __init__(self, fragments=None, error: Exception | None = None):
        self.fragments = list(fragments or [])
        self.error = error
        self.calls = []

    async def recall(self, *, query="", scope="", persona_id="", k=5, event=None):
        self.calls.append({"query": query, "k": k, "event": event})
        if self.error is not None:
            raise self.error
        return list(self.fragments)


class FakeEmotionProvider:
    """假的情感提供者：返回固定情感上下文，或直接抛异常。"""

    def __init__(self, context=None, error: Exception | None = None):
        self.context = context
        self.error = error

    def __call__(self, event=None):
        if self.error is not None:
            raise self.error
        return self.context


def make_config(**collab):
    """构造带协作配置的 ConfigManager。"""
    from astrbot_plugin_angel_heart.core.config_manager import ConfigManager

    return ConfigManager(
        {
            "analyzer_model": "mock-model",
            "collab": dict(collab),
        }
    )


def make_msg(name: str, text: str) -> dict:
    """构造一条最小消息字典。"""
    return {
        "role": "user",
        "content": text,
        "sender_name": name,
        "sender_id": name,
        "timestamp": 0.0,
    }


def ready_answers(reply=0.9, questioned=0.8, interesting=0.3, strategy="answer_question"):
    """构造一组 Jev 就绪答案。"""
    return {
        "should_reply": {"type": "noul", "noul": reply},
        "is_questioned": {"type": "noul", "noul": questioned},
        "is_interesting": {"type": "noul", "noul": interesting},
        "reply_strategy": {"type": "choice", "choice": strategy},
    }


def register_memory(contents):
    """登记一个返回给定记忆要点的假记忆服务。"""
    service = FakeMemoryService(
        [MemoryFragment(id=str(i), content=text) for i, text in enumerate(contents)]
    )
    get_collab().register_memory_service(service)
    return service


def register_emotion():
    """登记一个固定情感状态的假提供者。"""
    provider = FakeEmotionProvider(
        EmotionContext(available=True, favor=70, intimacy=20, stage="恋人")
    )
    get_collab().register_emotion_provider(provider)
    return provider


class TestDecisionContextCollect:
    """DecisionContextProvider.collect 的行为。"""

    @pytest.mark.asyncio
    async def test_without_service_returns_empty(self):
        """没有注册任何服务时返回空串，不抛异常。"""
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))
        assert await provider.collect(event=None, query="在吗") == ""

    @pytest.mark.asyncio
    async def test_returns_structured_summary(self):
        """有服务时返回结构化摘要：记忆要点 + 情感状态。"""
        register_memory(["他喜欢猫", "上周说过想去北海道"])
        register_emotion()
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        text = await provider.collect(event=None, query="在吗")

        assert "<决策上下文>" in text
        assert "<可用记忆>" in text
        assert "他喜欢猫" in text
        assert "上周说过想去北海道" in text
        assert "<当前情感>" in text
        assert "关系阶段=恋人" in text
        assert "好感=70" in text
        assert "亲密=20" in text

    @pytest.mark.asyncio
    async def test_summary_keeps_only_digest_not_full_text(self):
        """只带摘要：超长记忆原文被截断，不整段塞进决策提示词。"""
        long_text = "他喜欢猫" + "补充说明" * 200
        register_memory([long_text])
        register_emotion()
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        text = await provider.collect(event=None, query="在吗")

        assert "他喜欢猫" in text
        assert long_text not in text
        assert len(text) <= MAX_CONTEXT_CHARS

    @pytest.mark.asyncio
    async def test_service_error_degrades_to_empty(self):
        """服务抛异常时静默降级为空串。"""
        get_collab().register_memory_service(
            FakeMemoryService(error=RuntimeError("记忆服务炸了"))
        )
        get_collab().register_emotion_provider(
            FakeEmotionProvider(error=RuntimeError("情感服务炸了"))
        )
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        assert await provider.collect(event=None, query="在吗") == ""

    @pytest.mark.asyncio
    async def test_contract_layer_error_never_raises(self, monkeypatch):
        """契约层本身炸掉时也不能把异常带进决策主流程。"""

        async def boom(*args, **kwargs):
            raise RuntimeError("契约层炸了")

        monkeypatch.setattr(dc, "collect_memory_context", boom)
        monkeypatch.setattr(dc, "collect_emotion_context", boom)
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        assert await provider.collect(event=None, query="在吗") == ""

    @pytest.mark.asyncio
    async def test_collab_disabled_returns_empty(self):
        """collab.enabled 关闭时不取任何上下文。"""
        register_memory(["他喜欢猫"])
        register_emotion()
        provider = DecisionContextProvider(make_config(enabled=False, decision_context=True))

        assert await provider.collect(event=None, query="在吗") == ""

    @pytest.mark.asyncio
    async def test_decision_context_disabled_returns_empty(self):
        """collab.decision_context 关闭时决策层不取上下文。"""
        register_memory(["他喜欢猫"])
        register_emotion()
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=False))

        assert await provider.collect(event=None, query="在吗") == ""

    @pytest.mark.asyncio
    async def test_dict_config_form_supported(self):
        """配置以 dict 形态给出时开关同样生效。"""
        provider = DecisionContextProvider({"collab": {"enabled": False}})
        assert await provider.collect(event=None, query="在吗") == ""

        provider = DecisionContextProvider({"collab": {"enabled": True}})
        assert provider.enabled() is True
        assert provider.decision_context_enabled() is True

    @pytest.mark.asyncio
    async def test_length_cap(self):
        """摘要总长度有上限：三条超长记忆 + 情感状态也不能超标。"""
        register_memory(["长" * 900, "长" * 900, "长" * 900, "长" * 900])
        register_emotion()
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        text = await provider.collect(event=None, query="在吗")

        assert text
        assert len(text) <= MAX_CONTEXT_CHARS
        assert len(text) <= 700

    @pytest.mark.asyncio
    async def test_length_cap_keeps_most_relevant_memory(self):
        """超预算时从最后一条记忆开始削，最相关的那条保持完整。"""
        register_memory(["第一条记忆" + "甲" * 200, "第二条记忆" + "乙" * 200])
        register_emotion()
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        text = await provider.collect(event=None, query="在吗")

        assert len(text) <= MAX_CONTEXT_CHARS
        assert "第一条记忆" in text
        assert "甲" * 200 in text

    @pytest.mark.asyncio
    async def test_memory_service_called_with_query_and_k(self):
        """召回按最新一条消息做查询词，条数固定为 3。"""
        service = register_memory(["他喜欢猫"])
        provider = DecisionContextProvider(make_config(enabled=True, decision_context=True))

        await provider.collect(event=None, query=build_query([make_msg("A", "在吗")]))

        assert service.calls[0]["query"] == "在吗"
        assert service.calls[0]["k"] == 3


class TestBuildQuery:
    def test_uses_latest_message(self):
        assert build_query([make_msg("A", "旧的"), make_msg("B", "新的")]) == "新的"

    def test_empty_dialogue(self):
        assert build_query([]) == ""
        assert build_query(None) == ""


class TestPromptInjection:
    """决策提示词的拼接方式。"""

    def _analyzer(self):
        from astrbot_plugin_angel_heart.core.llm_analyzer import LLMAnalyzer

        config = MagicMock()
        config.for_chat.return_value = config
        config.alias = "草王"
        config.reply_strategy_guide = "系统提示词正文"
        return LLMAnalyzer(MagicMock(), config)

    def test_empty_context_leaves_prompt_untouched(self):
        """摘要为空时提示词逐字不变：不留空标题。"""
        analyzer = self._analyzer()
        messages = [make_msg("A", "在吗")]

        _, prompt = analyzer._build_prompts([], messages)

        assert "决策上下文" not in prompt
        assert "可用记忆" not in prompt
        assert "当前情感" not in prompt

    def test_context_appended_at_the_end(self):
        """有摘要时整段追加在末尾，原有部分逐字不变。"""
        analyzer = self._analyzer()
        messages = [make_msg("A", "在吗")]
        context = "<决策上下文>\n<可用记忆>\n- 他喜欢猫\n</可用记忆>\n</决策上下文>"

        _, base = analyzer._build_prompts([], messages)
        _, prompt = analyzer._build_prompts([], messages, decision_context=context)

        assert prompt.startswith(base)
        assert "他喜欢猫" in prompt
        assert "决策上下文" in prompt


class TestDecisionChainWiring:
    """秘书链路与 Jev 链路都能拿到摘要。"""

    def _secretary(self, backend="llm"):
        from astrbot_plugin_angel_heart.core.config_manager import ConfigManager
        from astrbot_plugin_angel_heart.roles.secretary import Secretary

        config = ConfigManager(
            {
                "analyzer_model": "mock-model",
                "decision_backend": backend,
                "jev_decision": {
                    "enabled": True,
                    "proxy_url": "http://127.0.0.1:8770",
                    "proxy_protocol": "systemone",
                    "reply_mode": "threshold",
                    "reply_threshold": 0.6,
                    "questioned_threshold": 0.5,
                    "interesting_threshold": 0.5,
                    "max_state_chars": 1200,
                    "history_rounds": 4,
                },
                "wake_interaction": {"reply_even_not_questioned": True, "alias": "fairy"},
            }
        )
        return Secretary(config, context=None, angel_context=None)

    @pytest.mark.asyncio
    async def test_secretary_passes_context_to_analyzer(self):
        """秘书模型那条链路拿得到摘要。"""
        from astrbot_plugin_angel_heart.models.analysis_result import SecretaryDecision

        register_memory(["他喜欢猫"])
        secretary = self._secretary("llm")
        secretary.llm_analyzer.analyze_and_decide = AsyncMock(
            return_value=SecretaryDecision(
                should_reply=True,
                reply_strategy="策略",
                topic="话题",
                entities=[],
                facts=[],
                keywords=[],
            )
        )

        await secretary.perform_analysis([make_msg("A", "在吗")], [], "chat")

        kwargs = secretary.llm_analyzer.analyze_and_decide.await_args.kwargs
        assert "他喜欢猫" in kwargs["decision_context"]

    @pytest.mark.asyncio
    async def test_secretary_without_service_passes_empty_context(self):
        """协作层没有服务时，摘要为空串，提示词不受影响。"""
        from astrbot_plugin_angel_heart.models.analysis_result import SecretaryDecision

        secretary = self._secretary("llm")
        secretary.llm_analyzer.analyze_and_decide = AsyncMock(
            return_value=SecretaryDecision(
                should_reply=True,
                reply_strategy="策略",
                topic="话题",
                entities=[],
                facts=[],
                keywords=[],
            )
        )

        await secretary.perform_analysis([make_msg("A", "在吗")], [], "chat")

        kwargs = secretary.llm_analyzer.analyze_and_decide.await_args.kwargs
        assert kwargs["decision_context"] == ""

    @pytest.mark.asyncio
    async def test_jev_decision_receives_context(self):
        """Jev 决策那轮也能看到摘要。"""
        from astrbot_plugin_angel_heart.core.collab.jev_context import (
            current_decision_context,
        )

        register_memory(["他喜欢猫"])
        secretary = self._secretary("jev")

        seen = []

        class CapturingClient:
            async def evaluate(self, cfg, state, questions, idem=None):
                seen.append((state, current_decision_context()))
                return {"status": "ready", "answers": ready_answers()}

        secretary.jev_decider.client = CapturingClient()

        await secretary.perform_analysis([make_msg("A", "在吗")], [], "chat")

        assert seen
        assert "他喜欢猫" in seen[0][1]


class TestJevClientContextBlock:
    """Jev 传输边界的上下文追加。"""

    @pytest.mark.asyncio
    async def test_context_appended_to_state(self, monkeypatch):
        from astrbot_plugin_angel_heart.core.collab import jev_context
        from astrbot_plugin_angel_heart.core.jev_transport import JevClient

        captured = {}

        async def fake_evaluate(self, cfg, state, questions, idem=None):
            captured["state"] = state
            return {"status": "ready", "answers": {}}

        monkeypatch.setattr(JevClient, "evaluate", fake_evaluate)
        client = jev_context.DecisionContextJevClient()

        with jev_context.decision_context_scope("<决策上下文>\n- 他喜欢猫\n</决策上下文>"):
            await client.evaluate({}, "原始 state", {})

        assert captured["state"].startswith("原始 state")
        assert "他喜欢猫" in captured["state"]

    @pytest.mark.asyncio
    async def test_state_unchanged_without_context(self, monkeypatch):
        from astrbot_plugin_angel_heart.core.collab import jev_context
        from astrbot_plugin_angel_heart.core.jev_transport import JevClient

        captured = {}

        async def fake_evaluate(self, cfg, state, questions, idem=None):
            captured["state"] = state
            return {"status": "ready", "answers": {}}

        monkeypatch.setattr(JevClient, "evaluate", fake_evaluate)
        client = jev_context.DecisionContextJevClient()

        await client.evaluate({}, "原始 state", {})

        assert captured["state"] == "原始 state"
