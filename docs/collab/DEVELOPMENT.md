# AngelHeart · 协作开发文档（DEVELOPMENT）

> 适用分支：`feat/collab-phase1`（从 `master` 创建）。
> 本文档只描述**真实存在**的代码；每条结论都标注文件路径与符号名。
> 状态标记：**已实现** / **待实现** / **未验证** / **未发现**。

## 1. 仓库定位与职责

AngelHeart 在三插件协作里是**「是否接话」的唯一持有者**，同时是决策方与提供方：

| 角色 | 协作机制 | 状态 |
| --- | --- | --- |
| 服务提供方 | `@service_contract("reply-judge")`（`service_protocol.py:45`） | **已实现** |
| 协作上下文消费方 | ADR-0001 事件总线的「拉取」通道：`core/collab/decision_context.py` | **已实现** |
| 事件总线契约副本持有方 | `collab/memory_collab.py`（四仓逐字节一致） | **已实现** |

**本仓库负责的能力**

- 前台入账与双防抖调度（`roles/front_desk.py`、`core/debounce_manager.py`）。
- 秘书决策：`llm` 后端走 `core/llm_analyzer.py`；`jev` / `hybrid` 后端走 `core/jev_decider.py` + `core/jev_transport.py`（判定请求发往宿主原生判断层）。
- 读空气信号（当前发送者、消息指向、对话疲劳等）：`core/jev_air.py`。
- 精力与疲劳下限、最近一次真实决策记忆：`core/last_decisions.py`、`core/chat_sources.py`。
- 对外提供 `reply-judge` 只读服务，让别的插件不必再实现一套接话判断。

**本仓库不做的事**（接手者不要在这里加）

- 不持有情绪与好感度的权威状态 —— 那是 emotionai_pro 的职责（`emotion-state`）。
- 不存储长期记忆 —— 记忆层（LivingMemory / AngelMemory）负责，本插件只**读**摘要。
- 不做学习链路（表达学习 / 黑话 / 审查）—— 那是 self_learning 的职责。
- 不替别的插件注入上下文；本插件只发布 / 读取自己职责范围内的内容。
- **未发现**本仓库消费任何其它插件的 AstrBot 插件服务（`ctx.service.require`）。

## 2. 分支与上游关系

| 项目 | 值 |
| --- | --- |
| 当前协作分支 | `feat/collab-phase1` |
| 分支起点 | `master`（`3da891f`），`master` 保留不动、不做 force push |
| 相对 `master` 的差异 | 领先 **2** 个提交 |
| fork 默认分支 | `master`（`3da891f`） |
| remote 情况 | `origin` 与 `upstream` **都指向同一个 fork 地址** `uuutt2023/astrbot_plugin_angel_heart`；真正的上游作者仓库 `kawayiYokami/astrbot_plugin_angel_heart` **未配置 remote** |

协作分支独有提交：

| commit | 说明 | 是否纯协作 |
| --- | --- | --- |
| `e139302` | chore(tests): 清理与三插件协作无关的测试文件，只保留协作必需用例 | 是 |
| `0df4738` | docs(collab): 记录统一协作分支 feat/collab-phase1 与协作方锚点 | 是 |

> **重要**：提供 `reply-judge` 的提交 `3da891f feat(service): 提供 reply-judge 插件服务`
> **已经在 `master` 上**。也就是说本分支相对 `master` 只多了测试治理与文档，
> 服务能力本身不是本分支独有。

插件 ID 取自 `metadata.yaml` 的 `author/name`（`author: kawayiYokami`，`name: astrbot_plugin_angel_heart`），
本 fork 保留上游署名 → 宿主里的插件 ID 是 `kawayiyokami/astrbot_plugin_angel_heart`，
**不是** GitHub 账号名 `uuutt2023`。消费方（self_learning）配置里必须填前者。

> **必须全小写**：宿主把 `author/name` 转小写生成插件 ID，`@requires_services`
> 会拒绝含大写字母的 ID（`Invalid plugin ID`），并直接中断服务绑定。
> 填 `kawayiYokami/...` 就是错的写法。

## 3. 架构与关键目录

```text
main.py                        插件入口；initialize() → _provide_plugin_services() 注册 reply-judge
service_protocol.py            @service_contract("reply-judge") 契约声明 + ReplyVerdict TypedDict
contract/reply-judge/__init__.pyi   契约类型存根（宿主据此发现服务名）
core/reply_judge_service.py    ReplyJudgeServiceImpl（不继承协议）+ provide_reply_judge_service()
core/jev_air.py                读空气信号：at_targets / refusal_signals / trailing_assistant_rounds
core/last_decisions.py         LastDecisionStore（最近一次真实决策，get(chat_id)）
core/chat_sources.py           ChatSourcesStore（群来源登记，list_sources()）
core/collab/decision_context.py DecisionContextProvider：拉记忆 / 情感摘要 → 结构化决策上下文
core/collab/jev_context.py     Jev 传输层的决策上下文注入（contextvar 按任务隔离）
core/angel_heart_context.py    AngelHeartContext（全局上下文管理器：账本、状态机等）
collab/memory_collab.py        ADR-0001 事件总线契约（四仓逐字节一致）
verification/                  四插件协作的可复现验证脚本（5 个检查点）
tests/                         保留的协作相关单测 + _removed_tests.md
docs/adr/                      ADR-0001 原文与验证报告
_conf_schema.json              配置（协作组 collab、Jev 组 jev_decision）
```

**协作调用链**

```text
消息到达 main.py:smart_reply_handler（event_message_type，priority=-10）
  └─ roles/front_desk.py::FrontDesk.handle_event()      入账
       └─ core/debounce_manager.py::DebounceManager.schedule()  放行最后边界事件
            └─ roles/secretary.py::Secretary.handle_message_by_state()
                 ├─ llm 后端：core/llm_analyzer.py
                 └─ jev / hybrid 后端：core/jev_decider.py（判定经 core/jev_transport.py 走宿主判断层）

对外提供（插件服务）：
main.py:159 initialize()
  └─ main.py:167 _provide_plugin_services()
       └─ main.py:181 provide_reply_judge_service(self)
            └─ core/reply_judge_service.py:253 provide_reply_judge_service()
                 └─ core/reply_judge_service.py:270 service.provide((ReplyJudgeService, ReplyJudgeServiceImpl(self)))

对外只读（ADR-0001 事件总线）：
core/collab/decision_context.py:162 DecisionContextProvider.collect()
  └─ collab/memory_collab.py:512 collect_memory_context() / :570 collect_emotion_context()
main.py:388 _log_collab_context()
  └─ main.py:394-395 read_emotion_context(event) / read_memory_context(event)   只写日志
```

> `event.angelheart_context`（`main.py:231-252` 读取的 JSON 载荷，键含 `chat_records` /
> `secretary_decision` / `error`）与 `core/angel_heart_context.py:22` 的 `AngelHeartContext`
> **是两个不同的东西**：前者是挂在事件上的 JSON 旁路载荷，后者是全局上下文管理器（账本、状态机）。
> 同名极易误读，改代码前先分清。

## 4. 三插件协作数据流与时序

```mermaid
sequenceDiagram
    participant U as 用户消息
    participant AH as angel_heart
    participant MEM as 记忆层 (livingmemory / angel_memory)
    participant EA as emotionai_pro
    participant SL as self_learning
    U->>AH: on_message (event_message_type)
    AH->>AH: 前台入账 + 双防抖
    AH->>AH: DecisionContextProvider.collect() 拉记忆 / 情感摘要
    MEM-->>AH: 记忆上下文（digest）
    EA-->>AH: 情感上下文（digest）
    AH->>AH: 秘书 / Jev 决策 → should_reply
    AH-->>U: should_reply=True 才唤醒主模型
    SL->>AH: ctx.service.require("kawayiyokami/astrbot_plugin_angel_heart", "reply-judge")
    AH-->>SL: {"should_reply": bool}；没把握时 {}
```

| 调用 | 方向 | 服务 ID / 通道 | 方法 | 参数 | 返回 | 错误处理 |
| --- | --- | --- | --- | --- | --- | --- |
| 判断这条消息是否值得回应 | 消费方 → 本仓库 | `reply-judge`（AstrBot 进程内插件服务） | `judge_reply` | `group_id: str`、`user_id: str`、`message: str`、`is_group: bool`（**均仅关键字**） | `ReplyVerdict`：`should_reply` / `reply_target` / `reply_strategy` / `reason` / `confidence`；没把握时返回 `{}` | 内部异常 → 记 warning 并返回 `{}`（`core/reply_judge_service.py`）；老宿主不支持服务 → 注册被跳过 |
| 拉记忆摘要 | 本仓库 → 记忆层 | ADR-0001 事件总线（**不是**插件服务） | `collect_memory_context`（`collab/memory_collab.py:512`） | `event` / `query` / `scope` / `persona_id` / `k` | 带 `digest()` 的上下文对象 | 未注册 → `None`；异常被吞 → 按「无记忆」处理 |
| 拉情感摘要 | 本仓库 → emotionai_pro | ADR-0001 事件总线（**不是**插件服务） | `collect_emotion_context`（`collab/memory_collab.py:570`） | `event` | 带 `digest()` 的上下文对象 | 同上 |

> `reply-judge` **没有** `get_user_emotion` 之类的接口，也不提供批量查询。
> `judge_reply` 是逐条调用、零模型调用、只读本地状态的判定。

## 5. 服务契约

### 5.1 作为提供方：`reply-judge`（已实现）

- 契约声明：`service_protocol.py:45` `@service_contract("reply-judge")`，类 `ReplyJudgeService(Protocol)`。
- 结果类型：`service_protocol.py:26` `ReplyVerdict(TypedDict, total=False)`，键：
  `should_reply: bool` / `reply_target: str` / `reply_strategy: str` / `reason: str` / `confidence: float`。
- 方法签名（`service_protocol.py:49`，仅关键字参数）：

  ```python
  async def judge_reply(
      self,
      *,
      group_id: str,
      user_id: str,
      message: str,
      is_group: bool,
  ) -> ReplyVerdict: ...
  ```

- 实现：`core/reply_judge_service.py:45` `ReplyJudgeServiceImpl`（**不继承**协议类，否则宿主 `provide()` 判定未实现）。
- 方法体：`core/reply_judge_service.py:163` `async def judge_reply(...)`。
- 注册：`core/reply_judge_service.py:253` `provide_reply_judge_service(plugin, service=None) -> bool`
  → `:270` `service.provide((ReplyJudgeService, ReplyJudgeServiceImpl(plugin)))`；
  由 `main.py:159 initialize()` → `:167 _provide_plugin_services()` → `:181` 调用。
- 类型存根：`contract/reply-judge/__init__.pyi`。宿主 `discover_service_names(root)` 只扫插件根目录的
  `contract/<service-id>/__init__.pyi`，放别处消费方发现不了服务名。
- 返回值必须 JSON 兼容（纯 dict）。

**判定规则（`core/reply_judge_service.py` 的 `judge_reply`，按优先级）**

| # | 条件 | 返回 |
| --- | --- | --- |
| 1 | 用户明确拒绝（`core/jev_air.py:95 refusal_signals`） | `should_reply=False`，策略「用户明确拒绝」，confidence 0.8 |
| 2 | 连续自说自话 ≥ 3 轮（`core/jev_air.py:82 trailing_assistant_rounds`） | `should_reply=False`，策略「自说自话疲劳」，confidence 0.6 |
| 3 | 精力低于本会话下限 | `should_reply=False`，策略「精力不足」，confidence 0.7 |
| 4 | 私聊（`is_group=False`） | `should_reply=True`，策略「私聊默认回应」，confidence 0.9 |
| 5 | 文本点名到本会话昵称（`core/jev_air.py:72 at_targets`） | `should_reply=True`，策略「点名回应」，confidence 1.0 |
| 6 | 群聊未被点名 → 沿用本会话最近一次真实决策（`core/last_decisions.py:71 LastDecisionStore.get`，新鲜度窗口 600 秒） | 沿用上次结论，confidence 0.5 |
| 7 | 其它情况没把握 | `{}`（**空字典**，调用方据此回退自己的判断） |

整个实现**不调用任何模型**、只读本地状态，单次调用毫秒级。

**注册时机与失败语义**

- `provide()` 只能在 `Star.initialize()` 期间调用（宿主用 `service._lifecycle(metadata)` 包住 `initialize()`）。
- 老宿主没有 `ctx.service` 时，`provide_reply_judge_service()` 返回 `False` 并记一条 info 日志，插件照常运行。
- `main.py:167 _provide_plugin_services()` 整体包了 try/except，注册失败只记 warning —— 对外服务是旁路能力，不能把插件启动带崩。

### 5.2 作为消费方

- **未发现**本仓库通过 `ctx.service.require()` 消费其它插件的 AstrBot 插件服务。
- ADR-0001 侧读取记忆层 / 情感层的上下文，走的是 `collab/memory_collab.py` 的事件总线「拉取」通道，
  不是插件服务契约，因此不适用 AstrBot ≥ 4.30.4 的版本要求。

## 6. 配置项

### 6.1 协作组 `collab`（`_conf_schema.json:468`）

| 配置键 | 类型 | 默认值 | 作用 |
| --- | --- | --- | --- |
| `collab.enabled` | bool | `true` | ADR-0001 协作总开关；关闭后本插件不读取任何协作上下文，行为与协作开启前一致 |
| `collab.decision_context` | bool | `true` | 决策层是否使用记忆 / 情感摘要；关闭后决策提示词与协作开启前完全一致（摘要为空 → 整段省略） |

> **这两个开关不影响 `reply-judge` 服务的注册**。服务注册在 `initialize()` 里无条件尝试，
> 与 `collab.enabled` 解耦 —— 消费方是否启用由消费方自己的配置决定。

### 6.2 Jev 判断组 `jev_decision`（`_conf_schema.json`）

| 配置键 | 类型 | 默认值 | 作用 |
| --- | --- | --- | --- |
| `jev_decision.enabled` | bool | `false` | 启用 Jev 判断；关闭时只走 LLM 秘书 |
| `jev_decision.decision_provider_id` | string | `""` | 判断提供商 ID（`_special: select_provider_decision`）；留空＝用宿主当前启用的判断提供商 |
| `jev_decision.reply_bias` | float | `0.0` | 回复倾向偏置，正数＝更爱接话，负数＝更谨慎 |
| `jev_decision.reply_mode` | string | `sample` | 概率判定方式：`sample`（按概率抽样）/ `threshold`（超过阈值） |
| `jev_decision.reply_threshold` | float | `0.6` | `threshold` 模式下的接话阈值 |
| `jev_decision.questioned_threshold` | float | `0.5` | 「被追问」的概率阈值 |
| `jev_decision.interesting_threshold` | float | `0.5` | 「话题值得参与」的概率阈值 |
| `jev_decision.max_state_chars` | int | `1200` | 发送给判断层的上下文长度上限 |
| `jev_decision.history_rounds` | int | `4` | 除当前消息外额外带入的历史条数 |
| `jev_decision.air_reading` | bool | `true` | 读空气增强：把发送者、消息指向、疲劳等信号写进上下文 |
| `jev_decision.ignore_image_judgment` | bool | `false` | 忽视图片判断：纯图片消息直接不回复 |
| `jev_decision.transcribe_image_with_model` | bool | `false` | 不忽视图片时，先用图片理解模型转述再交给 Jev |
| `jev_decision.prompt` | text | `""` | Jev 提示词；留空＝用内置提示词 |

> `jev_decision.enabled` 默认 **false**；关闭时 `decision_backend=llm` 完全不受影响。
> `decision_provider_id` 依赖宿主的判断提供商（AstrBot ≥ 4.29.4 提供该层）。

## 7. 开发环境与运行

- AstrBot 版本：
  - 插件服务 `@service_contract` / `ctx.service` 需要 **AstrBot ≥ 4.30.4**；老宿主上跳过注册，属正常。
  - Jev 判定走宿主原生判断层，需要 **AstrBot ≥ 4.29.4**；更老时回落到秘书模型。
- 安装：把仓库放进 AstrBot 的 `data/plugins/` 目录由宿主导入。
  插件 ID = `metadata.yaml` 的 `author/name` 转小写 = `kawayiyokami/astrbot_plugin_angel_heart`。
- 依赖：`requirements.txt`（`pydantic`、`mdit_plain`、`Pillow` 等）；测试还需要 `pytest-asyncio`。
- 需要协作方同时安装才能验证端到端：self_learning（消费 `reply-judge`）。
  在 self_learning 侧填 `reply_judge_service_provider=kawayiyokami/astrbot_plugin_angel_heart`、
  `reply_judge_service_id=reply-judge`，并打开 `enable_reply_judge_delegation`。
- **测试环境规范（`AGENTS.md` 硬性前置）**：跑任何测试前先 `docker ps` 探查部署环境；
  存在 astrbot 容器时**必须**在容器内跑：

  ```bash
  docker exec astrbot sh -c "cd /AstrBot && python -m pytest data/plugins/astrbot_plugin_angel_heart/tests -q"
  ```

  禁止宿主机直跑 pytest（宿主机环境与容器不符，会超时或产生假结果）。
  测试桩统一放在 `tests/conftest.py`。

## 8. 测试

保留的测试文件（10 个 .py：1 个测试桩 + 9 个用例文件）：

| 文件 | 覆盖场景 | 本次摸底结果 |
| --- | --- | --- |
| `tests/test_reply_judge_service.py` | `reply-judge` 的 7 条判定规则、会话反查、异常降级 | 19 passed |
| `tests/test_collab_decision_context.py` | `DecisionContextProvider.collect()`、`build_decision_context()` 长度与裁剪 | 1 error（缺 `mdit_plain`） |
| `tests/test_jev_air.py` | 读空气信号：`at_targets` / `refusal_signals` / `trailing_assistant_rounds` / `build_air_context` | 14 passed / 8 failed（async 用例缺 `pytest-asyncio`） |
| `tests/test_decision_logic.py` | 决策逻辑 | 19 failed（缺 `pydantic`） |
| `tests/test_decision_provider_route.py` | Jev 判定请求走宿主原生判断层的路由与错误映射 | 2 passed / 12 failed（async 用例缺 `pytest-asyncio`） |
| `tests/test_last_decisions.py` | `LastDecisionStore` 最近决策存取 | 7 passed |
| `tests/test_chat_sources.py` | `ChatSourcesStore` 群来源登记 | 10 passed |
| `tests/test_chat_sources_front_desk.py` | chat_sources 与前台联用 | 1 error（缺 `mdit_plain`） |
| `tests/test_schema.py` | `_conf_schema.json` 结构 | 7 passed |
| `tests/conftest.py` | 测试桩（宿主替身） | — |

运行命令（**正式验收须在容器内**）：

```bash
docker exec astrbot sh -c "cd /AstrBot && python -m pytest data/plugins/astrbot_plugin_angel_heart/tests -q"
```

**沙箱实测结果（宿主机直跑，仅供摸底，不作为验收）**：
`59 passed / 39 failed / 2 errors`。失败原因全部是环境缺件，不是代码缺陷：

- 33 个失败：`async def functions are not natively supported` —— 缺 `pytest-asyncio`；
- 6 个失败：`ModuleNotFoundError: No module named 'pydantic'`（`models/analysis_result.py`）；
- 2 个收集错误：`ModuleNotFoundError: No module named 'mdit_plain'`。

**未验证项**：`reply-judge` 尚未在真实 AstrBot 实例中被消费方调用过（沙箱无 docker、无 AstrBot）；
容器内完整测试套件也**未验证**。

已删除的无关测试清单与理由见 `tests/_removed_tests.md`（58 个文件，内容可从 git 历史恢复）。

## 9. 已知限制与待办

| 事项 | 状态 | 说明 |
| --- | --- | --- |
| `reply-judge` 跨插件真实调用 | **未验证** | 需宿主 ≥ 4.30.4 + 同时安装 self_learning |
| 容器内完整测试套件 | **未验证** | 沙箱无 docker，无法满足 `AGENTS.md` 的硬性前置 |
| `reply-judge` 未覆盖秘书模型的新结论 | **已实现（设计取舍）** | 未点名时沿用 `LastDecisionStore` 最近一次真实决策（600 秒新鲜度窗口），不是实时重判 |
| `reply-judge` 不做模型判定 | **已实现（设计取舍）** | 只用本地信号，零模型调用、毫秒级；代价是拿不到「语气 / 话题价值」这类主观判断 |
| ADR-0001 四元组端到端验证 | **未验证** | `verification/run_all.sh` 需要 livingmemory / angel_memory / angel_heart / emotionai_pro 四仓同级目录 |
| 上游同步 | **待办** | `upstream` remote 指向的是本 fork，不是作者仓库 `kawayiYokami/astrbot_plugin_angel_heart`；需要对比上游时先正确配置 remote |
| 批量 / 聚合查询接口 | **待实现** | 契约里只有逐条 `judge_reply`；若消费方需要批量，需协作方新增方法并同步三仓契约 |

风险与注意事项：

- 服务 ID 必须是小写 kebab-case；`echo_me` / `EchoMe` 会被宿主拒绝。
- `provide()` 只能在 `initialize()` 期间调用；挪到别处宿主会抛 RuntimeError。
- 实现类不能继承协议类，否则宿主判定「没有真正实现该方法」。
- `judge_reply` 的 `group_id` 是**纯群号**，本插件内部按 `unified_msg_origin`（形如 `<平台>:GroupMessage:<群号>`）登记会话；
  实现里靠 `ChatSourcesStore.list_sources()` 反查，查不到就退回用群号本身当 key（读不到状态只会让判定缺少依据，不会报错）。
- 协议类体只允许公开 async 方法，类级 `__annotations__` 的键也要以 `_` 开头。
- `collab/memory_collab.py` 必须与另外三仓**逐字节一致**（由 `verification/check_contract.py` 校验）。
