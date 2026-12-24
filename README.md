# AngelHeart · 天使之心

![天使之心](logo.png)

**被点名才说话的群聊 AI——懂分寸，知进退。**

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![AstrBot Plugin](https://img.shields.io/badge/AstrBot-Plugin-blue)](https://github.com/Soulter/AstrBot)

她在群里是什么样？热闹的时候她安静听着，从不抢话；有人叫到她，她立刻接上，还会轻轻戳一下叫她的人；长文她不会直接刷屏，而是排成一张好看的长图发出来，连字体都能挑。聊久了她也会累，说得多就歇得久一点。

她更像个真正的群友，而不是每条消息都要插一句的复读机。

## 三个角色，各干各的

她不是那种自己判断、又自己开口的 AI。一条消息要过三道手：

- **前台**（不花钱）：把群聊整理成册，安排说话的节奏。
- **秘书**（轻量模型，很便宜）：看一眼气氛，决定这一句要不要接。觉得不必接，事情就到此为止——贵的模型根本不醒来。
- **助理**（你的主模型）：只在秘书放行后开口，负责把话说好听。

所以她既不会见话就接，也不会对着半句话作答。你打字的时候前台会等你说完，只让最后一句触发判断。

## 懂进退

她在群里只有两种状态：

- **离场**：默认安静潜水，只记不说话。只有被 @ 或叫到唤醒词才进场。也可以打开「离场应答」：群里刷复读、多人热聊的时候她冒出来回一句——只回一句，回完继续潜水。
- **在场**：被点名后加入聊天。之后接不接话，交给秘书看气氛；群聊安静一段时间，她自己就退场了，下次再叫她就好。

## 秘书的决策后端：轻量模型 / Jev 决策模型

秘书判断“该不该接话”可以用两种后端，在插件配置页的**秘书决策方式**里下拉选择：

| 方式 | 做什么 | 适合 |
|------|--------|------|
| `llm`（默认） | 轻量秘书模型读完整对话，产出完整决策（回复与否 + 策略 + 话题 + 实体） | 想要丰富上下文判断 |
| `jev` | 只用 [Jev 决策模型](https://jevmodel.org/zh/docs/) 做类型化判断，不调用大模型 | 只想要快、省 token |
| `hybrid` | 先用 Jev 廉价门控，通过后才调用秘书模型产出策略 | 兼顾成本与策略质量 |

Jev 是托管的**决策模型**：输入一段对话和一组类型化问题，返回 choice / score / noul 三种结构化答案，不生成文本。所以 Jev 路径能给出「要不要接话」「是否被追问」「话题有没有价值」「回复策略」，但给不出话题、实体、事实这些自由文本（话题用最新一条消息近似）。

- **只对输入 token 计费**，输出免费；单次调用通常 2–4 秒。
- **判定请求走 AstrBot 原生判断层**：Jev 的地址、Key、模型名在宿主的 WebUI「模型提供商 → 判断」里登记一次，插件只负责提交问题、读取答案，不再自己发 HTTP，也不再需要 Jev 决策网关。详见[走 AstrBot 原生判断提供商](#走-astrbot-原生判断提供商)。
- **概率怎么用**：Jev 的 noul 答案就是「该接话」的概率。插件有两种口径，在**Jev 决策**分组里用「概率判定方式」下拉切换：
  - `sample`（默认）：按概率抽样接话，回复率随置信度**平滑**变化——0.3 的消息有 30% 机会接话，0.9 的有 90%，没有阈值处的跳变；
  - `threshold`：概率超过阈值才接话，行为可复现、便于复盘，但阈值附近是硬跳变（0.59 不接、0.61 就接）。
  - 两种口径下「非提问也回复」「被追问 / 有兴趣」这两道证据门都照旧生效。
- **概率也管「说多少」**：Jev 路径下把握越小，允许的回复字数越少（置信度 0 → 半数额度，1 → 全额）；把握不足 0.5 时还会额外提示一句「只说最关键的一句」。
- **回复倾向可调**：Jev 对普通聊天的打分偏保守时，把「Jev 决策」分组里的「回复倾向」调成正数
  （比如 0.15），加在接话与话题价值两个概率上；调成负数则更谨慎。0 表示用模型原始判断。
  该偏置只作用在这两个主观判断上，「是否被追问」这种事实判断不受影响。
- **请求统一走宿主判断层**：Key、地址、模型、超时都在宿主的判断提供商那边配，插件这边只填「判断提供商」一项，详见[走 AstrBot 原生判断提供商](#走-astrbot-原生判断提供商)。
- **开关与参数在插件配置页的**Jev 决策**分组：`enabled` 总开关、`decision_provider_id`、`prompt`、`reply_mode`、`reply_bias` 与三个概率阈值。
- **需要 AstrBot ≥ 4.29.4**（宿主的判断层从这一版开始提供）。宿主更老时没有判断层，Jev 路径会明确提示并回落到秘书模型，`llm` 方式完全不受影响。
- **读空气增强**：把当前发送者、消息指向、对话疲劳等判断信号显式写进交给 Jev 的上下文，避免它对着平铺的对话自己猜。
- **图片处理**：「忽视图片判断」让图片不参与判定；「用图片理解模型转述」则先转述再交给 Jev。
- Jev 判定为「不回复」或调用失败时，本轮降级为不接话，不影响群聊。

细节见 [docs/architecture/jev_decision_backend.md](docs/architecture/jev_decision_backend.md)。

## 她也会累

说话是耗力气的，长篇大论尤其累。每次开口都会消耗能量，说得越多消耗越大；能量随时间慢慢恢复，耗光了她就先歇着，过一会儿又精神了。

- **点名永远有效**：再累也会应你的召唤（但会等上一轮说完，不抢麦）。
- **短回复恢复快**：两三句的短话耗能少，她更愿意常开口；长回复要多歇一会儿再说话。
- 具体数值都在「能量设置」里可调，默认值开箱即用。

## 长文不刷屏

回复超过字数阈值自动排成竖版长图再发，群里不再被长文刷屏。字体面板提供三款霞鹜字体随心切换——新晰黑、新致宋、文楷，没下载的点一下就自动下好；想用自己的字体，直接上传就行。

## 每个群可以不一样

人设、唤醒词、回复长度、能量、说话节奏，都能按群绑定配置模板；没绑定的群用全局默认。

插件页面里还有**联系人监控**：哪个群在场、剩多少能量、最近一次为什么回（或不回），三秒一刷尽收眼底。她最近十次「看到了什么、问了什么」的请求原文也随时可查——她说错话的时候，你可以直接翻她的记忆。

### 群聊发送者忽略与昵称唤醒冷却

在「点名与交互」中可配置以下两项，也可通过群聊绑定的模板分别覆盖；默认值保留原有行为。

| 配置项 | 默认值 | 行为 |
|--------|--------|------|
| `wake_interaction.ignored_sender_ids` | `[]` | 要忽略的群聊发送者 ID，使用字符串列表，例如 `["123456", "654321"]` |
| `wake_interaction.alias_wake_cooldown_seconds` | `1` | 昵称唤醒冷却秒数，支持小数；`0` 表示不限制 |

忽略规则在上游命令旁路之后执行：命中列表的群聊发送者，其后续消息会被停止，不写入新历史、不进入秘书或双防抖，也不会替换、加速或取消已有待处理请求。配置前已经写入的历史仍保留。

昵称冷却按完整会话来源（`unified_msg_origin`，含平台实例与群聊标识）独立计时，同一会话所有发送者共享。首次昵称点名放行后开始冷却；冷却期间再次叫昵称会按普通消息规则入账和调度，不会延长冷却。直接 @ 机器人、引用回复机器人和命令不受昵称冷却影响；两项配置都不影响私聊。

### 能量：助理也会累

- 刚上线时精力充沛，聊什么都有劲。
- 说一次话会消耗一部分精力；发言越长，消耗越多。
- 累了就先歇着，等精力恢复一些，再由秘书判断要不要接话。
- 如果有人直接点名助理，点名会进入对应防抖；到期放行仍受助理忙碌和休息门闩约束，但不受精力门槛限制。

具体规则：

- 每次秘书普通巡检前，会按**经过的时间**自动恢复一点精力，不会超过上限。
- 精力够，秘书才进入判断；精力不够，保留巡检记录并重新计时，等恢复后再判断。
- **点名巡检**和**离场一次性应答**不受精力限制；点名仍会检查助理忙碌和休息门闩。
- 助理发出回复后，按实际内容消耗精力：

```text
消耗 = 基础消耗（默认 14） + 有效字符数 × 每字符消耗（默认 0.12）
```

短回复耗能少、恢复快，可以更频繁接话；长回复耗能多，说完需要更长时间恢复。扣到下限后不再继续扣，不会把助理卡死。

默认数值：

| 参数 | 默认值 | 含义 |
|------|--------|------|
| 初始精力 / 上限 | 100 | 一开始精力充沛，恢复也不超过此值 |
| 精力下限 | -100 | 扣到底后不再继续扣 |
| 每秒恢复 | 0.6 | 大约 3 分钟从空恢复到满 |
| 回复基础消耗 | 14 | 每次开口的基础代价 |
| 每字符消耗 | 0.12 | 说得越多越累 |

精力按群独立保存在内存中，插件重启后回到初始值。`[能量设置]` 分组可调整全部参数；修改后新巡检立即生效，已有群的当前精力不重置。

### 群聊独立配置与联系人监控

不同群可以绑定不同配置模板：人设、唤醒词、回复长度、能量、回复节奏都可以按群定制。未绑定的群继续使用全局配置。模板中未覆盖的字段也继承全局配置。模板分组的「恢复全局配置」会清除该组覆盖，保存后持续跟随全局设置；全局设置页的「恢复默认」使用插件默认值。

插件页面提供「联系人监控」视图，实时查看每个群或私聊的运行状态：

- 当前是在场还是离场
- 剩余能量
- 巡检 / 等待进度
- 最近一次是否决定回复及原因

状态每 3 秒自动刷新。字段说明以插件 WebUI 和 `_conf_schema.json` 为准。

### 上下文与图片

- **群聊上下文接管**：完整对话连同发言人、时间戳一起交给助理，谁说的、什么时候说的，清清楚楚。私聊消息同样入册，由主框架直接回复。
- **按需图片理解**：模型需要看某张图的细节时才调用 `view_chat_image`。它只认本会话记录里出现过的图片路径（群聊和私聊都按「本会话」算）；当前模型自己能看图就直接看图，不能看图才转成文字描述。

## 插件服务

本插件把「这条消息要不要接话」的判断作为一个**进程内插件服务**提供出来，
同一台 AstrBot 里的其它插件可以直接取用，不必各自再实现一套接话逻辑。

- **服务 ID**：`reply-judge`（小写 kebab-case）
- **契约声明**：[service_protocol.py](service_protocol.py)
- **类型存根**：[contract/reply-judge/__init__.pyi](contract/reply-judge/__init__.pyi)

```python
verdict = await judge_reply(
    group_id="12345",   # 群 ID；私聊留空
    user_id="u_1",
    message="在吗",
    is_group=True,
)
```

返回值是纯 dict（JSON 兼容），`should_reply` 是必需布尔键：

| 键 | 含义 |
|---|---|
| `should_reply` | 是否应当回复；**没有把握时这个键不存在**，整条返回 `{}` |
| `reply_target` | 回复目标（点名到昵称时给出） |
| `reply_strategy` | 策略概述，例如「点名回应」「精力不足」 |
| `reason` | 判断理由 |
| `confidence` | 置信度 0~1 |

判定只用**本地信号**：明确拒绝、连续自说自话的疲劳、精力低于本会话下限、私聊、
文本点名到本会话昵称、以及沿用本会话最近一次秘书决策。
**不调用任何模型**，只读本地状态，单次调用毫秒级完成。

拿到的 `{}` 表示「本插件没有把握」，调用方应当回退到自己的判断逻辑。

需要宿主支持插件服务能力（AstrBot 4.30.5 已验证）；老宿主上本插件照常运行，只是不注册该服务。

<a id="collab-branch"></a>

## 协作分支（跨插件协作锚点）

| 项目 | 值 |
|---|---|
| 本仓库协作分支 | `feat/collab-phase1` |
| 本仓库协作提交 | `3da891f` feat(service): 提供 reply-judge 插件服务 |
| 协作方 emotionai_pro | `uuutt2023/astrbot_plugin_emotionai_pro` @ `feat/collab-phase1`（提供 `emotion-state`） |
| 协作方 self_learning | `uuutt2023/astrbot_plugin_self_learning` @ `feat/collab-phase1`（消费本插件的 `reply-judge`） |
| 宿主版本要求 | AstrBot ≥ 4.30.4（`@service_contract` / `ctx.service` 属 beta 能力） |

三个仓库统一使用 `feat/collab-phase1` 作为协作分支名。本分支从 `master` 创建，
`master` 保留不动、不做 force push。

插件 ID 取自 `metadata.yaml` 的 `author/name`，本 fork 保留上游署名，
因此消费方配置的 provider 仍是 `kawayiyokami/astrbot_plugin_angel_heart`（不是 GitHub 账号名）。

宿主会把 `author/name` **转成小写**生成插件 ID（`StarMetadata.plugin_id`），
`@requires_services` 也会拒绝含大写字母的 ID（`Invalid plugin ID`），
所以消费方必须填全小写。

协作开发与交接文档：

- [协作开发文档](docs/collab/DEVELOPMENT.md) —— 职责边界、分支与上游关系、协作数据流、服务契约、配置项、测试现状与已知限制。
- [协作交接文档](docs/collab/HANDOFF.md) —— 当前状态、已完成 / 未完成事项、交接前必须知道的坑、验证清单与跨仓库协作信息。


## 天使五件套

同一只粉毛天使的五个能力化身：

| 插件 | 能力 |
|------|------|
| [天使之心](https://github.com/kawayiYokami/astrbot_plugin_angel_heart) | 智能群聊/私聊交互，懂分寸、知进退 |
| [天使之眼](https://github.com/kawayiYokami/astrbot_plugin_angel_eye) | 聊天记录查询 |
| [天使之笑](https://github.com/kawayiYokami/astrbot_plugin_angel_smile) | 表情包管理 |
| [天使之魂](https://github.com/kawayiYokami/astrbot_plugin_angel_memory) | AI 记忆与认知 |
| [天使的画笔](https://github.com/kawayiYokami/astrbot_plugin_angel_brush) | 说话出图、发图改图 |

### Jev 入口怎么填

判定请求统一走 AstrBot 的原生判断层：**WebUI「模型提供商 → 判断」**里新增一个判断提供商，
类型选 `System One / Jev`（旧的「请求协议」开关搬到了宿主那边——宿主同时内置了
`System One / Jev` 与 `OpenAI Decisions` 两种判断适配器，选哪个类型就等于选了哪种协议）。

AstrBot 4.30.5 已经内置了几套现成模板，选模板、填上 Key 就能用：

| 模板 | 接口地址（`api_base`） | 模型 | Key |
|---|---|---|---|
| TypeSafe System One | `https://api.typesafe.ai/v1/systemone` | `jev-latest` | `sk-` 开头 |
| OpenRouter System One | `https://openrouter.ai/api/v1/systemone` | `jev-latest` | `sk-or-` 开头 |
| Vercel System One | `https://ai-gateway.vercel.sh/typesafe/v1/systemone` | `typesafe-ai/jev` | `sk-` 开头 |
| Custom System One | 自己填完整地址 | 自己填 | 自己填 |

「接口地址」填基础地址时宿主会自动补 `/systemone`；要精确指定端点就填以 `/systemone`
结尾的地址，或填以 `/` 结尾的完整地址（按原样请求，不补后缀）。

> 中转站（例如第三方代理 `https://jevtypesafeai.com/api/v1/decide`）没有预设，用
> 「Custom System One」填完整地址、末尾带上 `/` 即可。

### 走 AstrBot 原生判断提供商

AstrBot 从 **v4.29.4** 起提供原生判断层（Decision Provider），并内置了 System One 适配器，
可以直接对接 Jev。本插件通过 `context.decision` 调用你在 WebUI「模型提供商 → 判断」里
配置好的那个提供商——插件不再自己发 HTTP，也不再依赖
[astrbot_plugin_jev_gateway](https://github.com/uuutt2023/astrbot_plugin_jev_gateway)。

本插件的「Jev 决策」分组里只填一项——

- **判断提供商**：选第 1 步建好的那个判断提供商。AstrBot ≥ 4.30.5 时这是下拉框；
  更早的版本里是文本框，手填判断提供商的 id。留空＝用宿主当前启用的判断提供商。
- **Jev 提示词**：可自定义问 Jev 的话（大文本框）。留空＝用内置提示词；
  填了就替换主判定题的问法，其余判断不受影响

协议翻译（SystemOne ⇄ OpenAI Decisions）、响应校验、余额追踪由宿主的 System One 适配器接管；
插件只管把问题交出去、把答案读回来。

#### 从 Jev 决策网关迁移过来

上一版靠 Jev 决策网关：插件填「网关代理地址」与「请求协议」，Key、模型、超时都在网关那边配。
现在这两项配置已移除，改成：

1. 把网关里登记的 Jev 入口，原样搬到 WebUI「模型提供商 → 判断」里（类型选 System One / Jev，
   填好地址与 Key）；
2. 插件配置里选「[Jev 判断] → 判断提供商」＝刚建好的那个；
3. 「秘书决策方式」「Jev 提示词」「概率判定方式」「回复倾向」与三个阈值这些语义配置
   一项没变，原样保留。

调用失败时的降级策略也没变：`jev` 方式本轮不接话，`hybrid` 方式回落到秘书模型；
宿主里一个判断提供商都没有时，整条 Jev 路径按「未配置」处理并回落到秘书模型。

### 读空气增强

Jev 只看得到一串对话文本，光靠它很难稳定判断「这条是不是在跟我说话」「我是不是已经回太多了」。
参考 [astrbot_plugin_group_chat_plus](https://github.com/uuutt2023/astrbot_plugin_group_chat_plus)
的读空气思路，插件把这些判断信号显式写进交给 Jev 的上下文：

```
[Air reading]
Current sender: 小王 (ID: 888), role: 群友. Judge the current message from this person.
The current message mentions @李四 - it may be aimed at another member, not the assistant.
The assistant already replied 3 times in a row (moderate fatigue): be more selective.
The user recently signalled they want less talking ("别烦我"); do not push the conversation.
The assistant's own earlier replies (do not repeat them): 看着像童话绘本 | 你们说的应该是那个
```

信号全部来自账本里已有的消息，不额外调用模型：

| 信号 | 用途 |
|---|---|
| 当前发送者 | 别把历史里别人的话当成当前消息 |
| 消息指向 | @的是别人就别插嘴 |
| 连续回复轮次 | 连续回太多次就该收着点 |
| 拒绝信号 | 对方说过「别烦我」就别追着聊 |
| 自己的历史回复 | 助理说过的话在上下文里带标记，避免复读 |

同时四道判定题的提示词也写进了读空气判据（不接别人的话、不复读、不追着聊、连续回复要提高门槛）。

「Jev 决策」分组里的「读空气增强」默认打开；关掉后交给 Jev 的上下文与以前完全一样。

### 图片怎么处理

Jev 只吃文字，图片在它眼里就是一句「[图片]」。上下文里图片一多，判断就成了猜。
「Jev 决策」分组里有两个开关决定图片怎么办：

| 开关 | 效果 |
|---|---|
| 忽视图片判断 | 图片不参与判断：纯图片消息直接不回复，上下文里的图片占位也清掉 |
| 用图片理解模型转述 | 不忽视图片时打开：先用插件配置的图片理解模型转述图片，再把转述结果交给 Jev |

两个开关都不开＝保持原样（图片占位原样交给 Jev）。忽视优先于转述：两个都开时走忽视。

转述走插件自己的图片理解模型（配置里的「图片理解 Provider」），结果按图片内容哈希缓存，
同一张图不会重复花钱。转述失败时上下文里标「图片无法读取」，不影响本轮判定。

默认（两个开关都不开）时，图片占位原样交给 Jev。

忽视模式下，助理工作账本里的图片信息也一并剔除：任务里的 `[图片]` 占位去掉，
任务只剩图片的条目整条去掉（图片被忽视时这类条目没有意义），账本一条不剩就不带进上下文。



## 快速开始

前置：AstrBot 已安装并运行，至少一个可用的模型（推荐再配一个便宜的轻量模型当秘书）。

1. **市场安装**：在 AstrBot 的插件市场里搜「天使之心」。
2. **手动安装**：把本仓库克隆或下载到 AstrBot 的 plugins 目录。

装好后在插件配置里指定秘书模型，按需打开群聊上下文接管，就能开工了。所有配置都带中文说明，在 WebUI 里看着调即可。

## 想深挖

- 机制全景：[docs/angelheart_workflow.md](docs/angelheart_workflow.md)
- 上下文注入：[docs/angelheart_context_injection_guide.md](docs/angelheart_context_injection_guide.md)
- 主动应答 API：[docs/proactive_api_guide.md](docs/proactive_api_guide.md)
- 更新记录：[CHANGELOG.md](CHANGELOG.md)
- 开发约定：[AGENTS.md](AGENTS.md)

## 贡献

想让秘书改用 Jev 决策模型，就先在 WebUI「模型提供商 → 判断」里配好一个 System One / Jev 判断提供商，
再把「秘书决策方式」切到 `jev` 或 `hybrid`，并在「Jev 决策」分组里选上那个判断提供商；
不填也能用（用宿主当前启用的判断提供商），切回 `llm` 即可回到原来的行为。

欢迎提交 Issue 和 Pull Request。

## 许可证

本项目采用 GNU Affero General Public License v3 — 见 [LICENSE](LICENSE)。

## 致谢

- 感谢 [AstrBot](https://github.com/Soulter/AstrBot) 提供的平台
- 三款内置字体来自[霞鹜字体系列](https://github.com/lxgw)：[新晰黑](https://github.com/lxgw/LxgwNeoXiHei)、[新致宋](https://github.com/lxgw/LxgwNeoZhiSong) 遵循 IPA Font License 1.0，[文楷](https://github.com/lxgw/LxgwWenKai) 遵循 SIL OFL 1.1
- 感谢所有贡献者和用户的支持
