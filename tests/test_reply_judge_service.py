"""reply-judge 插件服务的契约合规与行为测试。

两条线：

1. 契约合规 —— 服务 ID 形态、协议声明方式、实现类与协议的关系、
   类型存根与协议是否一致；
2. 行为 —— 拒绝信号 / 疲劳 / 精力下限 / 私聊 / 点名 / 沿用最近决策 /
   没有把握时不给结论 / 读取失败降级。

全部用例都用假插件驱动，不依赖真实配置、账本与模型；断言只针对纯数据
返回值（JSON 兼容），这是宿主对插件服务的硬要求。
"""

import asyncio
import inspect
import re
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol

import pytest

from astrbot_plugin_angel_heart.core.reply_judge_service import (
    ReplyJudgeServiceImpl,
    provide_reply_judge_service,
)
from astrbot_plugin_angel_heart.service_protocol import ReplyJudgeService

SERVICE_ID = "reply-judge"
KEBAB_RE = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
CHAT_ID = "aiocqhttp:GroupMessage:g1"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
STUB_PATH = PLUGIN_ROOT / "contract" / SERVICE_ID / "__init__.pyi"


def run(coro):
    """跑一个协程并返回结果。

    仓库里其它异步用例用 pytest-asyncio；这组用例改用 asyncio.run，
    这样在没有装 pytest-asyncio 的环境里也能跑（容器外的轻量环境）。
    """
    return asyncio.run(coro)


# --------------------------------------------------------------------------
# 假插件
# --------------------------------------------------------------------------


class FakeConfigView:
    def __init__(self, alias="小爱", min_energy=-100.0):
        self.alias = alias
        self.min_energy = min_energy


class FakeConfigManager:
    def __init__(self, view):
        self._view = view

    def for_chat(self, chat_id):
        return self._view


class FakeChatSources:
    def __init__(self, sources=()):
        self._sources = list(sources)

    def list_sources(self):
        return list(self._sources)


class FakeLedger:
    def __init__(self, messages=(), boom=False):
        self._messages = list(messages)
        self._boom = boom

    def get_formal_context(self, chat_id):
        if self._boom:
            raise RuntimeError("账本读取失败")
        return list(self._messages)


class FakeDebounceManager:
    def __init__(self, energy=50.0):
        self._energy = energy

    def get_chat_energy(self, chat_id):
        return self._energy


class FakeLastDecisions:
    def __init__(self, entry=None):
        self._entry = entry

    def get(self, chat_id):
        return self._entry


def make_plugin(
    alias="小爱",
    min_energy=-100.0,
    energy=50.0,
    history=(),
    ledger_boom=False,
    decision=None,
    sources=None,
):
    """造一个只暴露本服务用到的几个成员的假插件。"""
    if sources is None:
        sources = [
            {
                "chat_id": CHAT_ID,
                "display_name": "测试群",
                "kind": "group",
                "first_seen": 0.0,
                "last_seen": 0.0,
            }
        ]
    return SimpleNamespace(
        config_manager=FakeConfigManager(FakeConfigView(alias, min_energy)),
        chat_sources=FakeChatSources(sources),
        angel_context=SimpleNamespace(
            conversation_ledger=FakeLedger(history, ledger_boom),
            debounce_manager=FakeDebounceManager(energy),
        ),
        last_decisions=FakeLastDecisions(decision),
        context=SimpleNamespace(service=None),
    )


def assistant_rounds(count):
    return [{"role": "assistant", "content": "我在"} for _ in range(count)]


def judge(plugin, message="今天天气不错", group_id="g1", user_id="u1", is_group=True):
    return run(
        ReplyJudgeServiceImpl(plugin).judge_reply(
            group_id=group_id,
            user_id=user_id,
            message=message,
            is_group=is_group,
        )
    )


# --------------------------------------------------------------------------
# 契约合规
# --------------------------------------------------------------------------


def test_service_id_is_lowercase_kebab_case():
    assert ReplyJudgeService.__astrbot_service_id__ == SERVICE_ID
    assert KEBAB_RE.fullmatch(SERVICE_ID)


def test_protocol_declares_only_public_async_methods():
    assert Protocol in ReplyJudgeService.__bases__
    public = [name for name in vars(ReplyJudgeService) if not name.startswith("_")]
    assert public == ["judge_reply"]
    for name in public:
        assert inspect.iscoroutinefunction(vars(ReplyJudgeService)[name])


def test_impl_does_not_inherit_the_protocol():
    # 宿主 provide() 要求实现类自带协程实现；继承 Protocol 会被判定成
    # 「没有真正实现该方法」而抛 ValueError。
    assert ReplyJudgeService not in ReplyJudgeServiceImpl.__mro__
    assert inspect.iscoroutinefunction(ReplyJudgeServiceImpl.judge_reply)
    assert "judge_reply" in vars(ReplyJudgeServiceImpl)


def test_contract_stub_matches_protocol():
    import ast

    assert STUB_PATH.is_file()
    tree = ast.parse(STUB_PATH.read_text(encoding="utf-8"))
    methods = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "ReplyJudgeService":
            for item in node.body:
                if isinstance(node, ast.ClassDef) and isinstance(
                    item, ast.AsyncFunctionDef
                ):
                    methods[item.name] = item
    assert "judge_reply" in methods
    kwargs = [arg.arg for arg in methods["judge_reply"].args.kwonlyargs]
    assert kwargs == ["group_id", "user_id", "message", "is_group"]
    protocol_params = [
        name
        for name, param in inspect.signature(
            ReplyJudgeService.judge_reply
        ).parameters.items()
        if param.kind is inspect.Parameter.KEYWORD_ONLY
    ]
    assert protocol_params == kwargs


def test_verdict_keys_match_contract_stub():
    from astrbot_plugin_angel_heart.service_protocol import ReplyVerdict

    stub_text = STUB_PATH.read_text(encoding="utf-8")
    for key in ("should_reply", "reply_target", "reply_strategy", "reason", "confidence"):
        assert key in ReplyVerdict.__annotations__
        assert key in stub_text


def test_provide_registers_the_service_on_host_registry():
    calls = []
    service = SimpleNamespace(provide=lambda payload: calls.append(payload))
    plugin = make_plugin()

    assert provide_reply_judge_service(plugin, service) is True
    assert len(calls) == 1
    declaration, implementation = calls[0]
    assert declaration is ReplyJudgeService
    assert isinstance(implementation, ReplyJudgeServiceImpl)


def test_provide_skipped_when_host_has_no_service_registry():
    plugin = make_plugin()
    assert provide_reply_judge_service(plugin) is False


def test_provide_failure_does_not_break_plugin_startup():
    def boom(payload):
        raise RuntimeError("宿主注册失败")

    service = SimpleNamespace(provide=boom)
    plugin = make_plugin()
    assert provide_reply_judge_service(plugin, service) is False


# --------------------------------------------------------------------------
# 行为
# --------------------------------------------------------------------------


def test_refusal_signal_blocks_reply():
    verdict = judge(make_plugin(), message="别烦我了")
    assert verdict["should_reply"] is False
    assert "拒绝" in verdict["reply_strategy"]


def test_trailing_assistant_rounds_trigger_fatigue():
    verdict = judge(make_plugin(history=assistant_rounds(3)), message="嗯嗯")
    assert verdict["should_reply"] is False
    assert "疲劳" in verdict["reply_strategy"]


def test_low_energy_blocks_reply():
    plugin = make_plugin(energy=-150.0, min_energy=-100.0)
    verdict = judge(plugin)
    assert verdict["should_reply"] is False
    assert "精力" in verdict["reply_strategy"]


def test_private_chat_defaults_to_reply():
    verdict = judge(make_plugin(), message="在吗", group_id="", is_group=False)
    assert verdict["should_reply"] is True
    assert "私聊" in verdict["reply_strategy"]


def test_alias_mention_forces_reply():
    verdict = judge(make_plugin(alias="小爱"), message="@小爱 你在吗")
    assert verdict["should_reply"] is True
    assert verdict["reply_target"] == "小爱"
    assert "点名" in verdict["reply_strategy"]


def test_group_reuses_last_decision():
    decision = {
        "chat_id": CHAT_ID,
        "decided_at": time.time(),
        "should_reply": True,
        "summary": "话题相关，值得回复",
    }
    verdict = judge(make_plugin(decision=decision))
    assert verdict["should_reply"] is True
    assert verdict["reply_strategy"] == "话题相关，值得回复"


def test_stale_decision_is_ignored():
    decision = {
        "chat_id": CHAT_ID,
        "decided_at": time.time() - 7200,
        "should_reply": True,
        "summary": "很久以前的决策",
    }
    verdict = judge(make_plugin(decision=decision))
    assert verdict == {}
    assert "should_reply" not in verdict


def test_no_signal_returns_empty_verdict():
    verdict = judge(make_plugin())
    assert verdict == {}
    assert "should_reply" not in verdict


def test_resolve_chat_id_maps_group_number_to_unified_origin():
    impl = ReplyJudgeServiceImpl(make_plugin())
    assert impl._resolve_chat_id("g1", True) == CHAT_ID
    assert impl._resolve_chat_id("", False) == ""


def test_ledger_failure_degrades_to_empty_verdict():
    verdict = judge(make_plugin(ledger_boom=True))
    assert verdict == {}
    assert "should_reply" not in verdict


def test_verdict_is_json_compatible():
    import json

    verdict = judge(make_plugin(alias="小爱"), message="@小爱 在吗")
    assert json.loads(json.dumps(verdict, ensure_ascii=False)) == verdict
