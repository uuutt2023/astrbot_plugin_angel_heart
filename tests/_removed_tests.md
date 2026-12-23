# angel_heart 测试文件清理清单

本清单记录本仓库在协作分支统一过程中移除的测试文件。文件内容可从 git 历史恢复（协作分支重命名前的提交）。

| 原文件 | 原测试目标 | 移除原因 |
| --- | --- | --- |
| `tests/manual_test_llm_analyzer_json_robustness.py` | 手动测试脚本：验证 LLMAnalyzer 对异常 JSON 输出的鲁棒性。 | 手动 / 冒烟脚本（非标准 pytest 用例） |
| `tests/native_cron_wakeup_smoke.py` | Run with pytest --noconftest against real AstrBot session and event types. | 手动 / 冒烟脚本（非标准 pytest 用例） |
| `tests/native_runtime_pipeline_smoke.py` | Run with installed AstrBot: pytest --noconftest tests/native_runtime_pipeline_smoke.py. | 手动 / 冒烟脚本（非标准 pytest 用例） |
| `tests/test_assistant_message_contract.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_astrbot_history_fallback.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_chat_profile_override.py` | ConfigManager.for_chat 覆盖视图测试：模板字段优先、未绑定回退全局、非模板字段不受影响。 | 与三插件协作无关（ConfigManager.for_chat 覆盖视图测试：模板字段优先、未绑定回退全局、非模板字段不受影响。） |
| `tests/test_chat_profile_store.py` | ChatProfileStore 单元测试：模板 CRUD、绑定、持久化、字段白名单。 | 与三插件协作无关（ChatProfileStore 单元测试：模板 CRUD、绑定、持久化、字段白名单。） |
| `tests/test_cold_start_supplement.py` | 冷启动补种的幂等：同一会话在进程生命周期内只补一次。 | 与三插件协作无关（冷启动补种的幂等：同一会话在进程生命周期内只补一次。） |
| `tests/test_collect_media.py` | 未接管上下文时的媒体收集。 | 与三插件协作无关（未接管上下文时的媒体收集。） |
| `tests/test_config_hot_reload.py` | 配置热更新测试：改配置后组件下一轮就吃到新值，不留构造时快照。 | 与三插件协作无关（配置热更新测试：改配置后组件下一轮就吃到新值，不留构造时快照。） |
| `tests/test_config_migration.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_context_compression.py` | 压力测试：上下文压缩算法 | 与三插件协作无关（压力测试：上下文压缩算法） |
| `tests/test_context_organize.py` | 消息管理与上下文压缩边界测试。 | 与三插件协作无关（消息管理与上下文压缩边界测试。） |
| `tests/test_dual_debounce_boundaries.py` | 群聊双防抖 / 扣押边界测试。 | 与三插件协作无关（群聊双防抖 / 扣押边界测试。） |
| `tests/test_echo_current_run.py` | Echoes count matching user text within the triggering event's window. | 与三插件协作无关（Echoes count matching user text within the triggering event's window.） |
| `tests/test_empty_reply_work_closure.py` | 空正文回复的工作账本收口。 | 与三插件协作无关（空正文回复的工作账本收口。） |
| `tests/test_explicit_reply_metadata.py` | Explicit reply IDs survive request rebuilding and both compaction paths. | 与三插件协作无关（Explicit reply IDs survive request rebuilding and both compaction paths.） |
| `tests/test_font_manager.py` | 字体获取与「没就绪就不转图」的测试。 | 与三插件协作无关（字体获取与「没就绪就不转图」的测试。） |
| `tests/test_group_tool_visibility.py` | 群聊工具可见性回归：秘书轻量/助理完整、整理条件保留 | 与三插件协作无关（群聊工具可见性回归：秘书轻量/助理完整、整理条件保留） |
| `tests/test_history_tool_pairs.py` | Historical selection boundaries keep tool exchanges replayable. | 与三插件协作无关（Historical selection boundaries keep tool exchanges replayable.） |
| `tests/test_image_understanding_tool.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_imitated_message_header.py` | 清洗助理正文开头模仿用户消息的时间戳与消息 ID。 | 与三插件协作无关（清洗助理正文开头模仿用户消息的时间戳与消息 ID。） |
| `tests/test_issue_48_multimodal_images.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_issue_84_wake_controls.py` | Issue #84: ignored group senders and alias-only wake cooldowns. | 与三插件协作无关（Issue #84: ignored group senders and alias-only wake cooldowns.） |
| `tests/test_jev_decision_backend.py` | 钉死 Jev 决策后端：状态拼装、限额预检、概率映射、秘书调度分支与可视化配置。 | 与三插件协作无关（钉死 Jev 决策后端：状态拼装、限额预检、概率映射、秘书调度分支与可视化配置。） |
| `tests/test_jev_images.py` | 钉死 Jev 判定前的图片处理：模式解析、消息预处理与秘书分支。 | 与三插件协作无关（钉死 Jev 判定前的图片处理：模式解析、消息预处理与秘书分支。） |
| `tests/test_leave_reply_profile_cooldown.py` | Leave replies use the effective cooldown of their own chat profile. | 与三插件协作无关（Leave replies use the effective cooldown of their own chat profile.） |
| `tests/test_load_image_bytes.py` | 测试：ConversationLedger._load_image_bytes 对裸本地路径的兼容性 | 与三插件协作无关（测试：ConversationLedger._load_image_bytes 对裸本地路径的兼容性） |
| `tests/test_logging_policy.py` | 日志规范守卫：插件运行时只允许使用 astrbot 提供的 logger。 | 与三插件协作无关（日志规范守卫：插件运行时只允许使用 astrbot 提供的 logger。） |
| `tests/test_lone_speaker.py` | 同一人自说自话没人接：第三种离场应答的判定。 | 与三插件协作无关（同一人自说自话没人接：第三种离场应答的判定。） |
| `tests/test_long_text_image.py` | 长回复转长图测试。 | 与三插件协作无关（长回复转长图测试。） |
| `tests/test_media_cache.py` | 测试：ImageCache 缓存读写、去重、清理 + File 组件筛选 | 与三插件协作无关（测试：ImageCache 缓存读写、去重、清理 + File 组件筛选） |
| `tests/test_media_cleanup_defer.py` | 媒体缓存延迟清理测试。 | 与三插件协作无关（媒体缓存延迟清理测试。） |
| `tests/test_message_hits.py` | 点名命中：非人文本清洗 + 带词边界的短语匹配（issue #103）。 | 与三插件协作无关（点名命中：非人文本清洗 + 带词边界的短语匹配（issue #103）。） |
| `tests/test_message_processor_time_dedup.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_no_text_event_boundaries.py` | 戳一戳事件入口无视测试。 | 与三插件协作无关（戳一戳事件入口无视测试。） |
| `tests/test_on_demand_image_understanding.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_output_rewrite_period.py` | 句末句号清理（换行符之前的中文句号）测试。 | 与三插件协作无关（句末句号清理（换行符之前的中文句号）测试。） |
| `tests/test_participation_preset.py` | 提示词文档结构测试。 | 与三插件协作无关（提示词文档结构测试。） |
| `tests/test_patrol_snapshot.py` | DebounceManager.patrol_snapshot 巡检快照测试。 | 与三插件协作无关（DebounceManager.patrol_snapshot 巡检快照测试。） |
| `tests/test_persona_rewrite.py` | Persona examples survive ledger takeover without becoming chat history. | 与三插件协作无关（Persona examples survive ledger takeover without becoming chat history.） |
| `tests/test_poke_on_reply.py` | 决定回复时戳触发者测试。 | 与三插件协作无关（决定回复时戳触发者测试。） |
| `tests/test_quote_prefix_body.py` | Synthetic coverage for body text immediately after a quote marker. | 与三插件协作无关（Synthetic coverage for body text immediately after a quote marker.） |
| `tests/test_quote_target.py` | 引用目标协议测试：编号入库、抬头渲染、前缀解析、出站插 Reply。 | 与三插件协作无关（引用目标协议测试：编号入库、抬头渲染、前缀解析、出站插 Reply。） |
| `tests/test_recent_image_retention.py` | 历史图片：最近七条群友消息保留本体并由插件转成 data URI，更早的只留路径。 | 与三插件协作无关（历史图片：最近七条群友消息保留本体并由插件转成 data URI，更早的只留路径。） |
| `tests/test_reply_to_self_wake.py` | 引用自己消息视为点名：front_desk 入库命中与 is_event_wake 唤醒判定。 | 与三插件协作无关（引用自己消息视为点名：front_desk 入库命中与 is_event_wake 唤醒判定。） |
| `tests/test_request_rewrite_boundaries.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_request_ring.py` | 最近十次请求的快照测试。 | 与三插件协作无关（最近十次请求的快照测试。） |
| `tests/test_sender_role.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_silence_interrupts_agent.py` | 闭嘴要打断进行中的 agent 执行。 | 与三插件协作无关（闭嘴要打断进行中的 agent 执行。） |
| `tests/test_strip_invalid_context_images.py` | （无模块级说明） | 与三插件协作无关（（无模块级说明）） |
| `tests/test_summary_image_refs.py` | 摘要附图片路径与媒体保留测试。 | 与三插件协作无关（摘要附图片路径与媒体保留测试。） |
| `tests/test_summary_message_role.py` | 摘要消息角色约束测试。 | 与三插件协作无关（摘要消息角色约束测试。） |
| `tests/test_tool_chain_pairing.py` | 出请求前的工具链收口测试。 | 与三插件协作无关（出请求前的工具链收口测试。） |
| `tests/test_tool_send_cleanup.py` | 工具直发消息的文本清理。 | 与三插件协作无关（工具直发消息的文本清理。） |
| `tests/test_web_api_ledger.py` | 账本查看接口：只读、一次全量、图片转述要带出来。 | 与三插件协作无关（账本查看接口：只读、一次全量、图片转述要带出来。） |
| `tests/test_web_api_quart.py` | web_api 冒烟测试：quart 回退路径下路由注册与 CRUD/绑定全流程。 | 与三插件协作无关（web_api 冒烟测试：quart 回退路径下路由注册与 CRUD/绑定全流程。） |
| `tests/test_work_ledger_injection.py` | 工作账本与系统提醒注入测试。 | 与三插件协作无关（工作账本与系统提醒注入测试。） |

合计移除 58 个测试文件。
