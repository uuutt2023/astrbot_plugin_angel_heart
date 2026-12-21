"""Jev 决策请求走 AstrBot 原生判断层：发问题、读答案。

网关那一套（地址、协议名、幂等键、HTTP 状态码映射）整份换掉：
现在插件只把问题交给宿主的 `context.decision`，自己不发 HTTP。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent

QUESTION = {
    "should_reply": {
        "type": "noul",
        "instructions": "Should the assistant join in this group chat?",
        "criteria": {
            "true": "The assistant can speak up usefully here.",
            "false": "The assistant should stay out of it.",
        },
    },
    "reply_strategy": {
        "type": "choice",
        "instructions": "How should the assistant take part?",
        "criteria": {
            "answer_question": "Answer the question that was asked.",
            "stay_silent": "Stay silent; nothing needs to be said.",
        },
    },
}


class FakeDecisionService:
    """宿主判断层的替身：记录调用，按预设给答案或抛异常。"""

    def __init__(self, answers=None, error=None):
        self.answers = answers or {}
        self.error = error
        self.calls = []

    async def ask(self, questions, state=None, *, provider_id=None):
        self.calls.append(
            {"questions": questions, "state": state, "provider_id": provider_id}
        )
        if self.error is not None:
            raise self.error
        return dict(self.answers)


class FakeContext:
    """带（或不带）宿主判断层的 context 替身。"""

    def __init__(self, decision=None):
        if decision is not None:
            self.decision = decision


def _client(context):
    from astrbot_plugin_angel_heart.core.jev_transport import JevClient

    return JevClient(context)


class TestNativeQuestions:
    """语义层的问题描述要原样翻译成宿主的判断题对象。"""

    @pytest.mark.asyncio
    async def test_noul_becomes_boolean_question(self):
        from astrbot.api.provider import DecisionBooleanQuestion

        service = FakeDecisionService()
        client = _client(FakeContext(service))
        await client.evaluate({"decision_provider_id": "jev-main"}, "state", QUESTION)

        question = service.calls[0]["questions"]["should_reply"]
        assert isinstance(question, DecisionBooleanQuestion)
        assert question.instructions == "Should the assistant join in this group chat?"
        # noul 题的 criteria 只有 true / false，宿主会校验这一点
        assert dict(question.criteria) == {
            "true": "The assistant can speak up usefully here.",
            "false": "The assistant should stay out of it.",
        }

    @pytest.mark.asyncio
    async def test_choice_becomes_choice_question(self):
        from astrbot.api.provider import DecisionChoiceQuestion

        service = FakeDecisionService()
        client = _client(FakeContext(service))
        await client.evaluate({}, "state", QUESTION)

        question = service.calls[0]["questions"]["reply_strategy"]
        assert isinstance(question, DecisionChoiceQuestion)
        assert set(question.criteria) == {"answer_question", "stay_silent"}

    @pytest.mark.asyncio
    async def test_provider_id_is_passed_through(self):
        service = FakeDecisionService()
        client = _client(FakeContext(service))
        await client.evaluate({"decision_provider_id": "jev-main"}, "state", QUESTION)

        assert service.calls[0]["provider_id"] == "jev-main"
        assert service.calls[0]["state"] == "state"

    @pytest.mark.asyncio
    async def test_empty_provider_id_uses_host_default(self):
        """没选判断提供商时用宿主当前启用的那个（provider_id 传 None）。"""
        service = FakeDecisionService()
        client = _client(FakeContext(service))
        await client.evaluate({}, "state", QUESTION)

        assert service.calls[0]["provider_id"] is None


class TestAnswerMapping:
    """宿主的答案要翻回判读层认得的形状。"""

    @pytest.mark.asyncio
    async def test_boolean_answer_becomes_noul(self):
        from astrbot.api.provider import DecisionBooleanAnswer, DecisionChoiceAnswer

        service = FakeDecisionService(
            {
                "should_reply": DecisionBooleanAnswer(probability=0.82),
                "reply_strategy": DecisionChoiceAnswer(
                    choice="answer_question",
                    probability=0.7,
                    probabilities={"answer_question": 0.7, "stay_silent": 0.3},
                    confidence=0.7,
                ),
            }
        )
        client = _client(FakeContext(service))
        result = await client.evaluate({}, "state", QUESTION)

        assert result["status"] == "ready", result
        answers = result["answers"]
        assert answers["should_reply"] == {"noul": 0.82}
        assert answers["reply_strategy"]["choice"] == "answer_question"
        assert answers["reply_strategy"]["probabilities"]["stay_silent"] == 0.3


class TestFailures:
    """判断层出问题时降级，不许把异常抛给调用方。"""

    @pytest.mark.asyncio
    async def test_decision_error_is_reported_not_raised(self):
        from astrbot.api.provider import DecisionError

        service = FakeDecisionService(error=DecisionError("boom"))
        client = _client(FakeContext(service))
        result = await client.evaluate({"decision_provider_id": "jev-main"}, "state", QUESTION)

        assert result["status"] == "error"
        # 日志要能定位：带 provider_id 和异常摘要
        assert "jev-main" in result["error_message"]
        assert "DecisionError" in result["error_message"]

    @pytest.mark.asyncio
    async def test_http_status_in_error_maps_to_status(self):
        """宿主把 HTTP 失败统一抛成 DecisionError，状态码要从消息里取出来。"""
        from astrbot.api.provider import DecisionError

        service = FakeDecisionService(
            error=DecisionError("System One endpoint returned HTTP 429")
        )
        client = _client(FakeContext(service))
        result = await client.evaluate({}, "state", QUESTION)

        assert result["status"] == "rate_limited"
        assert result["retryable"] is True
        assert "触发限流" in result["error_message"]

    @pytest.mark.asyncio
    async def test_unauthorized_is_not_retryable(self):
        from astrbot.api.provider import DecisionError

        service = FakeDecisionService(
            error=DecisionError("System One endpoint returned HTTP 401")
        )
        client = _client(FakeContext(service))
        result = await client.evaluate({}, "state", QUESTION)

        assert result["status"] == "unauthorized"
        assert result["retryable"] is False

    @pytest.mark.asyncio
    async def test_missing_decision_layer_is_unconfigured(self):
        """4.29.4 以下的宿主没有判断层：按未配置处理，不抛异常。"""
        client = _client(FakeContext())
        result = await client.evaluate({}, "state", QUESTION)

        assert result["status"] == "unconfigured"
        assert result["retryable"] is False
        assert "4.29.4" in result["error_message"]

    @pytest.mark.asyncio
    async def test_provider_not_configured_is_unconfigured(self):
        """宿主一个判断提供商都没有：归类为未配置，调用方据此回落秘书模型。"""
        from astrbot.api.provider import DecisionError

        service = FakeDecisionService(
            error=DecisionError("Decision provider is not configured")
        )
        client = _client(FakeContext(service))
        result = await client.evaluate({}, "state", QUESTION)

        assert result["status"] == "unconfigured"
        assert result["retryable"] is False
        assert "模型提供商" in result["error_message"]

    @pytest.mark.asyncio
    async def test_timeout_is_reported(self):
        service = FakeDecisionService(error=TimeoutError())
        client = _client(FakeContext(service))
        result = await client.evaluate({}, "state", QUESTION)

        assert result["status"] == "timeout"
        assert result["retryable"] is True

    @pytest.mark.asyncio
    async def test_endpoint_is_redacted_from_log(self):
        """异常里的端点地址不写进日志。"""
        from astrbot.api.provider import DecisionError

        service = FakeDecisionService(
            error=DecisionError(
                "System One endpoint returned HTTP 401 from https://api.example.com/systemone"
            )
        )
        client = _client(FakeContext(service))
        result = await client.evaluate({"decision_provider_id": "p"}, "state", QUESTION)

        assert "https://api.example.com" not in result["error_message"]
        assert "<endpoint>" in result["error_message"]


class TestNoGatewayLeft:
    """插件里不该再有网关与自建 HTTP 的痕迹。"""

    #: 走 Jev 判断链路的那几个文件：它们不该再自己发 HTTP。
    JEV_DECISION_FILES = (
        "core/jev_transport.py",
        "core/jev_decider.py",
        "roles/secretary.py",
    )

    def test_no_gateway_fields_anywhere(self):
        """网关地址、协议名与网关插件的引用，插件里一份都不该剩。

        扫描范围是插件运行时代码。tests/ 与 verification/ 是开发工具：
        前者是本测试本身，后者是「网关残留检查」脚本——它必须写得出被禁的
        关键字才能检查，自指不算残留。运行时侧的严格扫描由
        verification/check_decision_drift.py 对 core/ roles/ collab/ 再做一遍。
        """
        forbidden = re.compile(
            r"proxy_url|proxy_protocol|"
            r"(?:import|from)\s+astrbot_plugin_jev_gateway",
            re.I,
        )
        for path in PLUGIN_ROOT.rglob("*.py"):
            if "tests" in path.parts or "verification" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            assert not forbidden.search(text), f"{path.name} 里还有网关痕迹"

    def test_jev_decision_path_sends_no_http(self):
        """Jev 判断链路不再自建 HTTP 会话。

        图片下载、字体下载、账本回传另有各��的 aiohttp 用法，不在本次迁移范围内。
        """
        forbidden = re.compile(r"aiohttp|ClientSession\(", re.I)
        for name in self.JEV_DECISION_FILES:
            path = PLUGIN_ROOT / name
            text = path.read_text(encoding="utf-8")
            assert not forbidden.search(text), f"{name} 里还在自己发 HTTP"
