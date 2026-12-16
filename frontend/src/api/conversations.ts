import type { ConversationDetail, ConversationSummary } from '@/types/conversation'
import { request } from './http'

export const listConversations = () => request<ConversationSummary[]>('/api/conversations')

export const createConversation = (title?: string) =>
  request<ConversationSummary>('/api/conversations', {
    method: 'POST',
    body: JSON.stringify(title ? { title } : {}),
  })

export const getConversation = (id: string) =>
  request<ConversationDetail>(`/api/conversations/${id}`)

export const deleteConversation = (id: string) =>
  request<void>(`/api/conversations/${id}`, { method: 'DELETE' })
