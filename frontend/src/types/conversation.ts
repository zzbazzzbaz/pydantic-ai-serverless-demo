export interface ConversationSummary {
  id: string
  title: string
  sandbox_id: string | null
  created_at: string
  updated_at: string
}

export interface ConversationDetail extends ConversationSummary {
  ui_messages_json: Record<string, unknown>[]
}
