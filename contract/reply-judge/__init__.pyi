from typing import Protocol, TypedDict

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
