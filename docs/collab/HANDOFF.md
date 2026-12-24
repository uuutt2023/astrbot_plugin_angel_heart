# AngelHeart · 协作交接文档（HANDOFF）

> 面向下一个接手三插件协作开发的开发者。分支：`feat/collab-phase1`。
> 配套开发文档：[DEVELOPMENT.md](DEVELOPMENT.md)

## 1. 当前状态摘要

| 项目 | 值 |
| --- | --- |
| 仓库 | `uuutt2023/astrbot_plugin_angel_heart` |
| 当前分支 | `feat/collab-phase1`（从 `master` 创建） |
| 最近关键 commit | `3da891f` feat(service): 提供 reply-judge 插件服务（**已在 `master` 上**）；本分支新增 `e139302`（测试治理）、`0df4738`（分支锚点文档） |
| fork 默认分支 | `master`（`3da891f`，未改动） |
| 相对 `master` 的差异 | 领先 2 个提交（测试清理 + 文档） |
| 协作功能完成度 | 提供 `reply-judge`：**已实现**；ADR-0001 决策上下文读取：**已实现**；跨插件真实调用：**未验证**（沙箱无 docker / AstrBot） |

**一句话**：现在本插件能把「这条消息要不要接话」以 `reply-judge` 服务的形式给同实例的其它插件用；
但还没有被 self_learning 在真实环境里调通过一次，容器内的完整测试也还没跑过。

## 2. 已完成事项

| 事项 | 涉及文件 | 状态 |
| --- | --- | --- |
| 声明 `reply-judge` 服务契约 | `service_protocol.py:45` `@service_contract("reply-judge")` + `ReplyVerdict` TypedDict | 已实现 |
| 实现只读判定服务 | `core/reply_judge_service.py:45` `ReplyJudgeServiceImpl`、`:163` `judge_reply`（7 条本地信号规则，零模型调用） | 已实现 |
| 在 `initialize()` 内注册服务 | `main.py:159 initialize()` → `:167 _provide_plugin_services()` → `:181` → `core/reply_judge_service.py:253 provide_reply_judge_service()` → `:270 service.provide(...)` | 已实现 |
| 提供契约类型存根 | `contract/reply-judge/__init__.pyi` | 已实现 |
| ADR-0001 决策上下文读取 | `core/collab/decision_context.py:140` `DecisionContextProvider`（`:162 collect()`） | 已实现 |
| Jev 传输层上下文注入 | `core/collab/jev_context.py`（contextvar 按任务隔离） | 已实现 |
| 协作配置组 | `_conf_schema.json:468` 的 `collab`（`enabled` / `decision_context`，默认均 true） | 已实现 |
| 事件总线契约副本 | `collab/memory_collab.py`（与另外三仓逐字节一致） | 已实现 |
| 协作相关单测 | `tests/test_reply_judge_service.py`、`tests/test_collab_decision_context.py` 等 9 个用例文件 + `tests/conftest.py` | 已实现 |
| 四插件可复现验证脚本 | `verification/`（`run_all.sh` + 5 个检查点） | 已实现（**未在四仓同级目录下跑过**） |
| ADR 文档 | `docs/adr/ADR-0001-memory-collaboration.md`、`docs/adr/ADR-0001-verification.md` | 已实现 |

**已通过的验证**

- `tests/test_reply_judge_service.py` → **19 passed**
- `tests/test_schema.py` → **7 passed**
- `tests/test_chat_sources.py` → **10 passed**
- `tests/test_last_decisions.py` → **7 passed**
- `tests/test_jev_air.py` → 14 passed / 8 failed（8 例为 async 用例，缺 `pytest-asyncio`）
- 宿主机直跑全量 → **59 passed / 39 failed / 2 errors**；失败全部源于缺 `pytest-asyncio` / `pydantic` / `mdit_plain`

> ⚠ 上面的宿主机直跑**只是摸底**。`AGENTS.md` 规定正式验收必须在 astrbot 容器内执行，
> 沙箱无 docker，**容器内测试属于未验证**。

## 3. 未完成事项与优先级

| 优先级 | 事项 | 涉及仓库 | 依赖 | 验收标准 |
| --- | --- | --- | --- | --- |
| **P0** | 在 astrbot 容器内跑通完整测试套件 | angel_heart | docker + astrbot 容器 | `docker exec astrbot sh -c "cd /AstrBot && python -m pytest data/plugins/astrbot_plugin_angel_heart/tests -q"` 全绿 |
| **P0** | 验证 self_learning 真实调用 `reply-judge` | angel_heart + self_learning | 宿主 ≥ 4.30.4 + 双方同时加载 | self_learning 日志出现 `[服务委托] …reply-judge`；其好感度分析门控按本插件结论放行 / 拦截 |
| **P1** | ADR-0001 四元组同级目录跑 `verification/run_all.sh` | 四个仓库 | 四仓目录同级 | 五个检查点全绿 |
| **P1** | 明确 `reply-judge` 的能力边界（本地信号 vs 模型结论） | angel_heart | 无 | 文档与实现一致：未点名时沿用 `LastDecisionStore` 最近一次真实决策（600 秒窗口），不是实时重判 |
| **P2** | 配置真正的上游 remote | angel_heart | 无 | `upstream` 目前指向本 fork 地址，不是作者仓库 `kawayiYokami/astrbot_plugin_angel_heart` |
| **P2** | `reply-judge` 是否需要批量 / 聚合接口 | angel_heart + self_learning | 消费方需求 | 契约变更需三仓同步（见第 6 节） |

> **跨仓库契约缺口现状**：self_learning 需要的 `reply-judge` **已有**；
> 反向，angel_heart **不消费**任何插件服务，因此没有「某协作方尚未提供接口」的缺口。
> 真实缺口是**端到端未验证**。

## 4. 交接前必须知道的坑

1. **分支命名**：三个仓库统一使用 `feat/collab-phase1`；本分支从 `master` 创建，`master` 保留不动、不做 force push。
2. **提供方提交已经在 `master` 上**：`3da891f feat(service): 提供 reply-judge 插件服务` 属于 `master`，
   本分支相对 `master` 只多测试治理与文档。不要以为「切到协作分支才有 reply-judge」。
3. **`origin` 与 `upstream` remote 指向同一个 fork 地址**：`upstream` **不是**上游作者仓库，
   用它做「与上游对比」会得到错误结论。
4. **插件 ID = `metadata.yaml` 的 `author/name` 转小写** = `kawayiyokami/astrbot_plugin_angel_heart`；
   消费方（self_learning）填 GitHub 账号名 `uuutt2023` 是错的，会静默回退；
   填成 `kawayiYokami/...`（大小写混合）会被宿主判为 `Invalid plugin ID` 并中断绑定。
5. **`event.angelheart_context` ≠ `core/angel_heart_context.py::AngelHeartContext`**：
   前者是挂在事件上的 JSON 旁路载荷（`main.py:231-252` 读取，键含 `chat_records` / `secretary_decision` / `error`），
   后者是全局上下文管理器（账本、状态机）。同名极易误读。
6. **`provide()` 只能在 `initialize()` 里调用**：宿主用 `service._lifecycle(metadata)` 包住 `initialize()`，
   挪到别处会抛 RuntimeError。`main.py:167 _provide_plugin_services()` 整体包了 try/except，注册失败只记 warning。
7. **实现类不能继承协议类**：`ReplyJudgeServiceImpl` 不能继承 `ReplyJudgeService`，
   否则宿主 `provide()` 用「方法是否是自己的协程」判定为未实现，抛 ValueError。
8. **服务 ID 必须小写 kebab-case**：`reply-judge`；`echo_me` / `EchoMe` 会被宿主拒绝。
9. **类型存根位置**：宿主 `discover_service_names(root)` 只扫插件根目录的 `contract/<service-id>/__init__.pyi`。
10. **测试必须先 `docker ps` 探查**（`AGENTS.md` 硬性前置）；有 astrbot 容器时必须在容器内跑，禁止宿主机直跑。
    测试桩统一放 `tests/conftest.py`。
11. **`collab.enabled` / `collab.decision_context` 只管事件总线侧的上下文读取**，
    **不影响 `reply-judge` 服务的注册** —— 服务注册在 `initialize()` 里无条件尝试。
12. **`judge_reply` 的 `group_id` 是纯群号**：本插件内部按 `unified_msg_origin`（`<平台>:GroupMessage:<群号>`）登记会话，
    实现里靠 `ChatSourcesStore.list_sources()` 反查；查不到就退回用群号本身当 key（读不到状态只会让判定缺少依据，不会报错）。
13. **已删除的测试是有意为之**：`tests/_removed_tests.md` 记录了 58 个与协作无关的测试
    （手动冒烟脚本、配置迁移、双防抖边界等）。不是「丢了」，需要时按清单从 git 历史取回。
14. **`collab/memory_collab.py` 必须与另外三仓逐字节一致**（由 `verification/check_contract.py` 校验）；
    改动要一次推四个仓库。

## 5. 验证清单

按顺序执行：

| # | 命令 / 操作 | 预期结果 | 失败排查 |
| --- | --- | --- | --- |
| 1 | `git checkout feat/collab-phase1 && git pull` | 分支存在且与远端一致 | 检查远端是否被改名 |
| 2 | `docker ps` | 能看到 astrbot 容器（**AGENTS.md 硬性前置**） | 沙箱无 docker → 正式验收需换环境 |
| 3 | `pip install -r requirements.txt`（或容器内已有依赖） | 依赖装好（`pydantic` / `mdit_plain` / `pytest-asyncio`） | 沙箱 pip 源不可达 |
| 4 | `docker exec astrbot sh -c "cd /AstrBot && python -m pytest data/plugins/astrbot_plugin_angel_heart/tests -q"` | 全部通过 | 缺 `pytest-asyncio` 会出现「async def functions are not natively supported」 |
| 5 | 宿主机摸底：`python3 -m pytest tests -q -o addopts="" --continue-on-collection-errors` | 缺依赖时与基线一致（59 passed / 39 failed / 2 errors） | 失败数不同 → 有真实回归 |
| 6 | 把插件目录放进 AstrBot `data/plugins/`，重启 AstrBot | 启动日志出现 `reply-judge` 注册成功 | 旧宿主（<4.30.4）会跳过注册，属正常 |
| 7 | 在 self_learning 填 `reply_judge_service_provider=kawayiyokami/astrbot_plugin_angel_heart`、`reply_judge_service_id=reply-judge`，打开 `enable_reply_judge_delegation` | self_learning 日志出现 `[服务委托] …reply-judge` | provider 拼写错或大小写不对（`uuutt2023/...` 静默失败；`kawayiYokami/...` 被宿主拒绝） |
| 8 | 群里发一条未被点名的消息，触发 LLM 请求 | self_learning 的好感度分析门控按本插件结论放行 / 拦截 | 服务未注册 → 宿主版本过低 |
| 9 | 服务不可用演练：临时把 self_learning 的 `reply_judge_service_id` 改错 | 对方回退本地判断，主流程不中断 | 若直接报错说明降级路径被破坏 |
| 10 | （可选）`COLLAB_REPOS=... bash verification/run_all.sh` | 五个检查点全绿 | 四仓目录需同级 |

> 第 2、4、6-9 步需要 **docker + astrbot 容器**或真实 AstrBot 实例；沙箱内无法执行。

## 6. 跨仓库协作信息

| 仓库 | 地址 | 分支 | 当前状态 | 与本仓库的关系 |
| --- | --- | --- | --- | --- |
| angel_heart（本仓库） | `uuutt2023/astrbot_plugin_angel_heart` | `feat/collab-phase1` | 提供 `reply-judge`；参与 ADR-0001 四元组 | — |
| self_learning | `uuutt2023/astrbot_plugin_self_learning` | `feat/collab-phase1` | 消费 `reply-judge`；提供 `learning-context` | 依赖本仓库的接话判断 |
| emotionai_pro | `uuutt2023/astrbot_plugin_emotionai_pro` | `feat/collab-phase1` | 提供 `emotion-state`；参与 ADR-0001 四元组 | 通过 ADR-0001 事件总线互读情感上下文 |

**本仓库依赖对方什么**

- ADR-0001 事件总线侧：记忆层提供 `MemoryContext`（`collect_memory_context`）、
  emotionai_pro 提供 `EmotionContext`（`collect_emotion_context`）。
  这些是**事件总线契约**，不是插件服务，没有 AstrBot 版本门槛。
- 插件服务侧：**无依赖**（本仓库不消费任何插件服务）。

**对方依赖本仓库什么**

- self_learning 通过 `ctx.service.require("kawayiyokami/astrbot_plugin_angel_heart", "reply-judge")`
  调用 `judge_reply(group_id=, user_id=, message=, is_group=)`，
  返回 `should_reply` / `reply_strategy` / `reason` / `confidence`；**没有把握时是 `{}`**，
  对方据此回退到自己的判断逻辑。

**契约变更同步要求**

- 改 `reply-judge` 的方法签名或返回键 → 必须同步改 self_learning 的
  `collab/reply_judge.py`（消费端契约 + 归一化）与 self_learning 的
  `collab/contracts/reply-judge/__init__.pyi`，
  并在两个仓库的 `docs/collab/` 更新契约段。
- 改 `collab/memory_collab.py` → livingmemory / angel_memory / angel_heart / emotionai_pro
  **四仓必须逐字节一致**，由 `verification/check_contract.py` 校验；改动要一次推四个仓库。
- **服务 ID 一旦发布不要改**：消费方配置里写的是字符串，改 ID 等于静默断链。
- **插件 ID（`author/name`）改动同理**，会让所有消费方的 provider 配置失效。

## 7. 变更记录

| 日期 | 变更 | commit |
| --- | --- | --- |
| 2026-12-24 | 修正文档中的插件 ID 表述：宿主插件 ID 全小写（`kawayiyokami/astrbot_plugin_angel_heart`），消费方填混合大小写会被判 `Invalid plugin ID` 并中断绑定 | `a0ce2ea` |
| 2026-12-23 | 分支统一为 `feat/collab-phase1`（从 `master` 创建）；清理 58 个与协作无关的测试；新增协作开发文档与交接文档 | `0df4738`（docs）、`e139302`（tests） |
| 2026-12-23（更早） | 提供 `reply-judge` 插件服务（**已在 `master` 上**） | `3da891f` |

> 后续重大改动（契约变更、判定规则调整、验证脚本变更）请在本表追加一行。
