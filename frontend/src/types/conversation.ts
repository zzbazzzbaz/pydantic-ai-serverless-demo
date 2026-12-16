export interface ConversationSummary {
  id: string
  project_id: string
  title: string
  updated_at: string
}

export interface ConversationDetail extends ConversationSummary {
  ui_messages: Record<string, unknown>[]
}
