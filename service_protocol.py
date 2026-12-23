"""AngelHeart 对外暴露的 AstrBot 插件服务契约。

本插件是「是否接话」这件事的**唯一持有者**：秘书模型（轻量模型）负责在
群聊里判断要不要开口，精力、疲劳、读空气等本地信号共同参与调度。

通过 ``ctx.service.provide()`` 把这套判断以只读服务暴露给同实例的其它
插件（例如 Self Learning 的上下文注入），让对方不必自己再实现一套「要不要
接话」的判断，也不必依赖本插件的内部结构。

服务 ID: ``reply-judge``（小写 kebab-case，宿主硬性要求）。

类型存根位于 ``contract/reply-judge/__init__.pyi``：宿主用它发现本插件
对外提供的服务名，调用方据此按 ID 取用。
"""

from typing import Protocol, TypedDict

from astrbot.api.star import service_contract

__all__ = [
    "ReplyVerdict",
    "ReplyJudgeService",
]


class ReplyVerdict(TypedDict, total=False):
    """一次「是否接话」的判定结果。"""

    should_reply: bool
    """是否应当回复。"""

    reply_target: str
    """回复目标（昵称或 ID）。"""

    reply_strategy: str
    """策略概述，例如「点名回应」「精力不足」。"""

    reason: str
    """判断理由，供日志与可解释性使用。"""

    confidence: float
    """置信度 0 ~ 1。"""


@service_contract("reply-judge")
class ReplyJudgeService(Protocol):
    """本插件对外提供的「是否接话」只读服务。"""

    async def judge_reply(
        self,
        *,
        group_id: str,
        user_id: str,
        message: str,
        is_group: bool,
    ) -> ReplyVerdict:
        """判断这条消息是否值得 Bot 回应。

        group_id 为群 ID（私聊时留空）；user_id 为发言者 ID；message 为消息
        正文；is_group 标明是否群聊。返回的键都是 JSON 兼容数据。

        没有把握时不返回 should_reply（空字典），调用方据此回退到自己的
        判断逻辑。
        """
        ...
