"""通过 AstrBot 原生判断提供商（Decision Provider）请求决策。

插件不再自己发 HTTP，也不再依赖 astrbot_plugin_jev_gateway：
Jev 的地址、Key、模型名都在宿主的「模型提供商 → 判断」里登记好，
插件只把问题交给宿主的判断层（`context.decision`），由宿主负责路由、
协议适配（System One / OpenAI Decisions）、响应校验与余额追踪。

协议翻译、幂等去重、余额追踪由宿主的 System One 适配器接管；
本模块只做两件事：把语义层的问题描述翻译成宿主的判断题对象，
再把宿主的答案翻译回判读层认得的形状——noul 题回成 ``{"noul": 概率}``，
choice 题回成 ``{"choice": 选中的选项 key}``。判读层因此一行都不用改。

宿主要 4.29.4 起才有判断层；更老的版本没有 `context.decision`，
这里按「未配置」处理，由调用方按后端策略降级。
"""

from __future__ import annotations

import asyncio
import math
import re
import time
from collections.abc import Mapping
from typing import Any

from astrbot.api import logger

DEFAULT_TIMEOUT_SEC = 8

#: 默��重试次数。宿主 DecisionService.ask 默认不开启重试，
#: 这一道退避是插件自己保留的（网关时代的同款口径）。
DEFAULT_RETRIES = 1

#: 宿主的判断层从 AstrBot 4.29.4 起才有。
MIN_ASTRBOT_VERSION = "4.29.4"

#: 判断层异常里的 HTTP 状态码 → 传输层状态。
#: 沿用网关时代同一套口径：判读层的 describe_failure 按这套词汇翻译日志。
_STATUS_BY_HTTP = {
    400: "invalid_request",
    401: "unauthorized",
    402: "insufficient_credits",
    403: "forbidden",
    404: "protocol_not_found",
    409: "conflict",
    413: "payload_too_large",
    422: "invalid_request",
    429: "rate_limited",
    500: "upstream_error",
    502: "upstream_error",
    503: "overloaded",
    504: "timeout",
    529: "overloaded",
}

#: 值得重试的状态（网关时代同一套口径：冲突、限流、上游故障、超时）。
_RETRYABLE_STATUSES = frozenset(
    {"conflict", "rate_limited", "upstream_error", "overloaded", "timeout"}
)

#: 状态码 → 一句人话，给日志看。
_HTTP_REASONS = {
    400: "请求参数不合法",
    401: "API Key 无效或已被禁用",
    402: "账户余额不足",
    403: "账户未激活或无权访问",
    404: "判断端点不存在",
    409: "上一次请求仍在处理中",
    413: "请求体过大",
    422: "请求参数不合法",
    429: "触发限流",
    500: "上游故障",
    502: "上游故障",
    503: "服务过载",
    504: "请求超时",
    529: "服务过载",
}

_HTTP_RE = re.compile(r"HTTP\s+(\d{3})")
_URL_RE = re.compile(r"https?://\S+")


def budget_seconds(cfg) -> float:
    """等待判断层的总预算（秒）。"""
    value = cfg.get("timeout_sec") if isinstance(cfg, dict) else None
    try:
        budget = float(value or DEFAULT_TIMEOUT_SEC)
    except (TypeError, ValueError):
        budget = DEFAULT_TIMEOUT_SEC
    return max(1.0, min(20.0, budget))


def probability(node):
    """从判读层的 noul 节点里取概率；非法值视为缺失。"""
    value = node.get("noul") if isinstance(node, dict) else None
    return (
        value
        if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1
        else None
    )


def resolve_provider_id(cfg) -> str:
    """用户选中的判断提供商 id；留空表示用宿主当前启用的判断提供商。"""
    if not isinstance(cfg, dict):
        return ""
    return str(cfg.get("decision_provider_id") or "").strip()


def summarize_error(exc: BaseException) -> str:
    """异常摘要：保留类型与可读原因，抹掉地址，避免把端点写进日志。"""
    text = str(exc).strip()
    detail = _URL_RE.sub("<endpoint>", text)[:200]
    head = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
    reason = _reason_for(exc)
    return f"{head}（{reason}）" if reason else head


def _reason_for(exc: BaseException) -> str:
    """异常里的 HTTP 状态码 → 一句人话。"""
    match = _HTTP_RE.search(str(exc))
    if not match:
        return ""
    return _HTTP_REASONS.get(int(match.group(1)), "")


def status_for_error(exc: BaseException) -> tuple[str, bool]:
    """把判断层抛出的异常归类成传输层状态 + 是否值得重试。

    宿主的判断适配器把各种失败统一抛成 DecisionError，
    靠消息里的特征区分：带 HTTP 状态码的是上游拒绝，
    "not configured" 是没配判断提供商，"timed out" 是超时，
    "invalid" 是响应不符合判断契约。
    """
    text = str(exc)
    lowered = text.lower()
    match = _HTTP_RE.search(text)
    if match:
        status = _STATUS_BY_HTTP.get(int(match.group(1)), "error")
        return status, status in _RETRYABLE_STATUSES
    if "not configured" in lowered:
        return "unconfigured", False
    if "timed out" in lowered or "timeout" in lowered:
        return "timeout", True
    if "invalid" in lowered or "no answer" in lowered:
        return "invalid_answer", False
    return "error", True


def build_native_questions(spec: Mapping[str, Any]) -> dict[str, Any]:
    """把语义层的问题描述翻译成宿主的判断题对象。

    语义层（core/jev_decider.py）保持不依赖 astrbot，用的是一份纯数据的
    问题描述，题型沿用 Jev 的 noul / choice 形态；这里一一对应到宿主：

    - noul → DecisionBooleanQuestion（criteria 的键只能是 true / false，
      宿主会校验；判读层原本就是这么写的，形状不用改）；
    - choice → DecisionChoiceQuestion（criteria 的键即选项 id，
      宿主回来的 choice 也是这个键）。
    """
    from astrbot.api.provider import (
        DecisionBooleanQuestion,
        DecisionChoiceQuestion,
    )

    questions: dict[str, Any] = {}
    for head, item in (spec or {}).items():
        if not isinstance(item, Mapping):
            continue
        kind = str(item.get("type") or "choice").strip().lower()
        instructions = str(item.get("instructions") or "").strip()
        criteria = item.get("criteria")
        if kind == "noul":
            questions[head] = DecisionBooleanQuestion(
                instructions=instructions,
                criteria=dict(criteria) if isinstance(criteria, Mapping) else None,
            )
        else:
            questions[head] = DecisionChoiceQuestion(
                instructions=instructions, criteria=dict(criteria or {})
            )
    return questions


def answer_to_jev_shape(answer: Any, kind: str) -> dict[str, Any]:
    """把宿主的答案翻回判读层认得的形状。

    判读层一直读 ``{"noul": 概率}`` 与 ``{"choice": 选项 key}``：
    noul 题对应宿主的 DecisionBooleanAnswer.probability，
    choice 题对应 DecisionChoiceAnswer.choice。形状一致，判读层不用改。
    """
    if isinstance(answer, Mapping):
        return dict(answer)
    if kind == "noul":
        value = getattr(answer, "probability", None)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return {"noul": float(value)}
        return {}

    result: dict[str, Any] = {}
    choice = getattr(answer, "choice", None)
    if isinstance(choice, str):
        result["choice"] = choice
    probabilities = getattr(answer, "probabilities", None)
    if isinstance(probabilities, Mapping):
        result["probabilities"] = {
            str(key): float(value)
            for key, value in probabilities.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
    confidence = getattr(answer, "confidence", None)
    if isinstance(confidence, (int, float)) and not isinstance(confidence, bool):
        result["confidence"] = float(confidence)
    return result


class JevClient:
    """只跟宿主判断层打交道的客户端。"""

    def __init__(self, context: Any = None):
        self.context = context
        self.closed = False
        self.last = {"status": "idle"}
        self.metrics = dict.fromkeys(("requests", "errors"), 0)

    def _decision_service(self):
        """宿主判断层；4.29.4 以下没有这一层，返回 None。"""
        return getattr(self.context, "decision", None)

    async def evaluate(self, cfg, state, questions) -> dict:
        """向判断提供商问一次。

        返回 ``{"status": "ready", "answers": {...}}`` 或 ``{"status": "<原因>"}``。
        """
        if self.closed:
            return {"status": "closed"}

        service = self._decision_service()
        if service is None:
            return {
                "status": "unconfigured",
                "retryable": False,
                "error_message": (
                    f"当前 AstrBot 没有判断层（需要 ≥ {MIN_ASTRBOT_VERSION}），"
                    "请升级 AstrBot 或把秘书决策方式改成 llm"
                ),
            }

        provider_id = resolve_provider_id(cfg)
        if not provider_id:
            logger.info(
                "AngelHeart[Jev]: 未显式指定判断提供商，使用宿主当前启用的判断提供商"
            )
        try:
            native = build_native_questions(questions)
        except Exception as exc:  # noqa: BLE001 - 题面不合法属于配置问题
            return {
                "status": "invalid_question",
                "retryable": False,
                "error_message": f"构造判断题失败：{summarize_error(exc)}",
            }

        timeout = budget_seconds(cfg)
        self.metrics["requests"] += 1
        started = time.monotonic()
        try:
            answers = await asyncio.wait_for(
                service.ask(native, state, provider_id=provider_id or None),
                timeout=timeout,
            )
        except (asyncio.TimeoutError, TimeoutError):
            self.metrics["errors"] += 1
            result = {
                "status": "timeout",
                "retryable": True,
                "error_message": f"判断请求超时（{timeout} 秒）",
            }
        except ValueError as exc:  # noqa: BLE001 - 题面不合宿主契约
            self.metrics["errors"] += 1
            result = {
                "status": "invalid_question",
                "retryable": False,
                "error_message": f"判断题不合宿主契约：{summarize_error(exc)}",
            }
        except Exception as exc:  # noqa: BLE001 - 判断层失败一律降级，不许炸掉插件
            self.metrics["errors"] += 1
            status, retryable = status_for_error(exc)
            message = f"判断提供商 {provider_id or '（宿主默认）'} 调用失败：{summarize_error(exc)}"
            if status == "unconfigured":
                message = (
                    "未配置可用的判断提供商"
                    + (f"（{provider_id}）" if provider_id else "")
                    + "：请到 WebUI「模型提供商 → 判断」里登记 Jev（System One）入口。"
                )
            result = {
                "status": status,
                "retryable": retryable,
                "error_message": message,
            }
        else:
            native_answers = answers or {}
            result = {
                "status": "ready",
                "answers": {
                    head: answer_to_jev_shape(
                        native_answers.get(head),
                        _kind_of(questions, head),
                    )
                    for head in (questions or {})
                },
                "retryable": False,
            }

        result["seconds"] = round(time.monotonic() - started, 3)
        self.last = {k: v for k, v in result.items() if k != "answers"}
        return result

    async def close(self) -> None:
        """原生判断层由宿主管理，插件这边没有会话要关。"""
        self.closed = True

    def status(self):
        return {
            "running": not self.closed,
            "last": dict(self.last),
            "metrics": dict(self.metrics),
        }


def _kind_of(questions: Mapping[str, Any], head: str) -> str:
    """取某个问题头的题型（noul / choice）。"""
    item = (questions or {}).get(head)
    if isinstance(item, Mapping):
        return str(item.get("type") or "choice").strip().lower()
    return "choice"
