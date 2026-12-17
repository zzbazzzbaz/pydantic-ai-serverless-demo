import type { ConversationDetail, ConversationSummary } from '@/types/conversation'
import { request } from './http'

export const listConversations = (projectId: string) =>
  request<ConversationSummary[]>(`/api/v1/projects/${projectId}/conversations`)

export const createConversation = (projectId: string, title?: string) =>
  request<ConversationSummary>(`/api/v1/projects/${projectId}/conversations`, {
    method: 'POST',
    body: JSON.stringify(title ? { title } : {}),
  })

export const getConversation = (projectId: string, conversationId: string) =>
  request<ConversationDetail>(`/api/v1/projects/${projectId}/conversations/${conversationId}`)

export const deleteConversation = (projectId: string, conversationId: string) =>
  request<void>(`/api/v1/projects/${projectId}/conversations/${conversationId}`, {
    method: 'DELETE',
  })
