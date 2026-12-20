/**
 * 模板字段定义，与后端 core/chat_profile.py 的 TEMPLATE_GROUPS 对齐。
 * hint 文案与官方 _conf_schema.json 对齐。
 * type: text | textarea | number | bool | list
 */

export interface FieldDef {
  key: string
  label: string
  type: 'text' | 'textarea' | 'number' | 'bool' | 'list'
  step?: number
  placeholder?: string
  hint?: string
}

export interface GroupDef {
  key: string
  label: string
  desc: string
  fields: FieldDef[]
}

export const GROUPS: GroupDef[] = [
  {
    key: 'wake_interaction',
    label: '怎么叫它、什么时候闭嘴',
    desc: '哪些叫法算点名、谁会被忽略、什么时候闭嘴、什么时候张嘴。',
    fields: [
      { key: 'alias', label: '唤醒词（怎么叫它）', type: 'text', placeholder: '如：AngelHeart', hint: '群里说出这些词就算点名；多个用 | 分隔。默认 AI|助手。' },
      { key: 'ignored_sender_ids', label: '忽略这些群成员（QQ 号）', type: 'list', hint: '仅群聊生效。填写发送者 QQ 号，可填多个；这些人的消息不会写入新记录，也不会触发判断或回复；已有记录保留。默认空列表，不忽略任何人。' },
      { key: 'alias_wake_cooldown_seconds', label: '叫到一次后，多久不再重复应答（秒）', type: 'number', step: 0.1, hint: '只对群聊里的唤醒词点名生效。叫到一次后，这段时间内再叫到只按普通消息处理；直接 @、引用回复、命令和私聊不受影响。填 0 表示不限制。默认 1 秒。' },
      { key: 'enter_on_mention_only', label: '只被点名才理人', type: 'bool', hint: '开启后，平时只有 @ 它或叫到唤醒词才会理人；关闭后，任何群消息都可能触发判断。' },
      { key: 'force_reply_when_summoned', label: '被点名就一定回复', type: 'bool', hint: '开启后，只要叫到人格名或唤醒词就直接回复；用唤醒词叫到时，还要受上面的冷却限制。' },
      { key: 'reply_even_not_questioned', label: '没被提问也愿意接话', type: 'bool', hint: '关闭时，只在有人求助或话题让它感兴趣时才回；开启后，打招呼和闲聊也可能回。' },
      { key: 'block_unapproved_wake_non_command', label: '判断不该回的点名直接拦掉', type: 'bool', hint: '开启后，被当成点名、但判断不该接的消息会被直接忽略。' },
      { key: 'slap_words', label: '掌嘴词', type: 'text', placeholder: '听到后闭嘴（用 | 分隔）', hint: '听到这些词就闭嘴；多个词用 | 分隔。默认：闭嘴。' },
      { key: 'speak_words', label: '张嘴词', type: 'text', placeholder: '闭嘴期间听到后重新开口（用 | 分隔）', hint: '闭嘴期间，听到这些词就重新开口；多个词用 | 分隔。默认：张嘴。' },
      { key: 'silence_duration', label: '闭嘴持续多久（秒）', type: 'number', step: 10, hint: '触发掌嘴词后，保持不主动说话的时间。默认 600（10 分钟）。' },
    ],
  },
  {
    key: 'leave_reply',
    label: '主动应答',
    desc: '没被点名时，它也可能主动接一句；每次只接一句，接完继续潜水。',
    fields: [
      { key: 'leave_echo_reply', label: '有人复读时主动接一句', type: 'bool', hint: '开启后，短时间内同一句话重复到设定次数，就主动回一句。' },
      { key: 'leave_dense_reply', label: '群里热聊时主动接一句', type: 'bool', hint: '开启后，短时间内多人连续发言达到设定条件，就主动回一句。' },
      { key: 'echo_detection_threshold', label: '同一句话重复几次算复读', type: 'number', step: 1, hint: '统计时间内，同一句话出现到这个次数就触发主动应答。' },
      { key: 'echo_detection_window', label: '复读按多久统计（秒）', type: 'number', step: 5, hint: '只统计最近这段时间里重复出现的同一句话。' },
      { key: 'dense_conversation_threshold', label: '多少条消息算热聊', type: 'number', step: 1, hint: '统计时间内消息数达到这个值，才认为群里正在热聊。' },
      { key: 'dense_conversation_window', label: '热聊按多久统计（秒）', type: 'number', step: 10, hint: '只统计最近这段时间里发出的消息。' },
      { key: 'min_participant_count', label: '至少几个人在聊才算热聊', type: 'number', step: 1, hint: '参与发言的人数达到这个值，才认为多人正在热聊。' },
      { key: 'leave_lone_reply', label: '冷场关怀', type: 'bool', hint: '有人连续说了几句却没人理，它主动接一句，把话头接住。' },
      { key: 'familiarity_cooldown_duration', label: '两次主动应答至少隔多久（秒）', type: 'number', step: 60, hint: '复读、热聊或冷场接话触发过一次后，这段时间内不会再主动开口。默认 1800（30 分钟）。' },
    ],
  },
  {
    key: 'reply_length',
    label: '回复字数',
    desc: '给模型的字数提醒，不会强行截断；出现触发词时改用更长的上限。',
    fields: [
      { key: 'focus_instructions', label: '哪些词会让它多说几句（空格分隔）', type: 'text', placeholder: '空格分隔，出现任一词就按更长上限回复', hint: '消息里出现任意一个词，这次就按更长的上限回复。默认：分析 总结 好好想想 为什么 到底。' },
      { key: 'normal_reply_max_chars', label: '平时回复最多多少字', type: 'number', step: 1, hint: '平时没有触发词时的字数上限。默认 20。' },
      { key: 'focus_reply_max_chars', label: '认真回答时最多多少字', type: 'number', step: 10, hint: '认真回答时的字数上限，不能小于上面的平时上限。默认 200。' },
    ],
  },
  {
    key: 'energy',
    label: '助理的精力',
    desc: '回复会消耗精力，过一会儿自动恢复；精力低时更少主动接话，被点名不受限制。',
    fields: [
      { key: 'initial_energy', label: '初始精力', type: 'number', step: 5, hint: '每个群刚开始算账时，给它的初始精力。默认 100。' },
      { key: 'max_energy', label: '精力上限', type: 'number', step: 5, hint: '恢复时最多涨到这个值。默认 100。' },
      { key: 'min_energy', label: '精力下限', type: 'number', step: 5, hint: '扣精力时最多扣到这个值。默认 -100。' },
      { key: 'recovery_per_second', label: '每秒自动恢复', type: 'number', step: 0.1, hint: '每隔一会儿自动回一点精力。默认每秒 0.6。' },
      { key: 'base_reply_cost', label: '回一次话扣多少', type: 'number', step: 0.5, hint: '只要真正回了话，就固定扣这些精力。默认 14。' },
      { key: 'reply_cost_per_character', label: '每多说一个字再扣多少', type: 'number', step: 0.01, hint: '按最终发出去的字数额外扣精力。默认每字 0.12。' },
    ],
  },
  {
    key: 'timing',
    label: '助理的作息',
    desc: '被叫到后先等多久、秘书多久看一眼群、回完话歇多久、被叫到后陪聊多久。',
    fields: [
      { key: 'waiting_time', label: '回完话歇多久（秒）', type: 'number', step: 1, hint: '回完一次话后，它会歇一会儿；这段时间里普通群消息先不重新判断，被点名可以提前。默认 30 秒。' },
      { key: 'assistant_debounce_time', label: '被点名后先等多久（秒）', type: 'number', step: 0.5, hint: '有人 @ 或叫到它后，先等一下，把大家补充的话合在一起，再交给秘书判断。默认 1 秒。' },
      { key: 'secretary_debounce_time', label: '秘书多久看一眼群（秒）', type: 'number', step: 1, hint: '没人点名时，秘书每隔这么久看一眼群，把陆续来的消息合起来，判断要不要主动接话；主动应答也按这个间隔触发。默认 30 秒。' },
      { key: 'accelerate_debounce_time', label: '等待中又被叫到，缩短到多久（秒）', type: 'number', step: 0.5, hint: '消息还在等待汇总时又有人叫到它，这次等待会立刻缩短到这么久再判断。默认 1 秒。' },
      { key: 'observation_timeout', label: '被叫到后陪聊多久（秒）', type: 'number', step: 10, hint: '被叫到后，它最多陪聊这么久；超过后，收到下一条消息时会回到安静潜水。默认 60 秒。' },
    ],
  },
]

export interface TemplateConfig {
  [groupKey: string]: Record<string, unknown>
}

export interface Template {
  id: string
  name: string
  description: string
  created_at: number
  updated_at: number
}

export interface TemplateDetail extends Template {
  config: TemplateConfig
}

export interface ChatItem {
  chat_id: string
  template_id: string | null
  display_name?: string
  kind?: string
}

export interface ChatStatusItem {
  chat_id: string
  display_name: string
  kind: string
  template_id: string | null
  status: {
    current_status: string
    duration_seconds: number
    duration_minutes: number
    has_assistant_debounce: boolean
    has_secretary_debounce: boolean
  }
  energy: number | null
  patrol: {
    waiting: 'secretary' | 'assistant' | 'rest' | ''
    remaining: number
    total: number
  }
  last_decision: {
    chat_id: string
    decided_at: number
    should_reply: boolean
    summary: string
  } | null
}

/** 请求里的一次工具调用（原文形态） */
export interface RequestToolCall {
  id: string
  type?: string
  function?: { name?: string; arguments?: string }
}

/** 请求里的一条消息：原文保留，只有内联图片变成大小标记 */
export interface RequestMessage {
  role: string
  content?: string | Array<Record<string, unknown>> | null
  tool_calls?: RequestToolCall[]
  tool_call_id?: string
}

/** 调用与回执的配对检查结果 */
export interface RequestPairing {
  ok: boolean
  missing: string[]
  orphan: string[]
  duplicate_call: string[]
  duplicate_result: string[]
}

/** 一次请求的快照 */
export interface RequestSnapshot {
  seq: number
  ts: number
  time: string
  chat_id: string
  source: 'secretary' | 'assistant' | string
  model: string
  message_count: number
  total_chars: number
  role_sequence: string[]
  tool_calls: number
  tool_results: number
  pairing: RequestPairing
  messages: RequestMessage[]
}

export interface RequestRingResponse {
  available: boolean
  chats: { chat_id: string; count: number }[]
  chat_id?: string
  items: RequestSnapshot[]
}

/** 账本里的一条消息（只读投影，字段由后端压平） */
export interface LedgerToolCall {
  id: string
  name: string
  arguments: string
}

export interface LedgerMessage {
  role: string
  sender_id: string
  sender_name: string
  timestamp: number | null
  content: string
  /** 图片转述：图片消息的 content 会被清空，正文在这里 */
  image_caption: string
  kind: string | null
  quote_no: number | null
  is_tool: boolean
  is_self: boolean
  source_message_id: string
  /** 这条消息发起的工具调用（assistant 才有） */
  tool_calls: LedgerToolCall[]
  /** 这条消息是哪个工具调用的回执（tool 才有） */
  tool_call_id: string
}

/** GET ledger/messages 的返回体 */
export interface LedgerMessagesResponse {
  chat_id: string
  total: number
  summary: string
  messages: LedgerMessage[]
}
