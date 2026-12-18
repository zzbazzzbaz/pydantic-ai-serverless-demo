<script setup lang="ts">
import { Chat } from '@ai-sdk/vue'
import { DefaultChatTransport, isToolUIPart, getToolName, type UIMessage } from 'ai'
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import { getConversation } from '@/api/conversations'
import { ApiError, getApiBaseUrl, getStoredToken } from '@/api/http'

const props = defineProps<{
  projectId: string
  projectName: string
  sandboxId: string | null
  conversationId: string
}>()

const emit = defineEmits<{
  'sandbox-updated': []
}>()

const chat = shallowRef<Chat<UIMessage> | null>(null)
const title = ref('')
const input = ref('')
const loadingHistory = ref(true)
const loadError = ref<string | null>(null)
const listRef = ref<HTMLElement | null>(null)

const messages = computed(() => chat.value?.messages ?? [])
const status = computed(() => chat.value?.status ?? 'ready')
const chatError = computed(() => chat.value?.error?.message ?? null)
const isBusy = computed(() => status.value === 'submitted' || status.value === 'streaming')

function buildChat(initialMessages: UIMessage[]): Chat<UIMessage> {
  return new Chat<UIMessage>({
    id: props.conversationId,
    messages: initialMessages,
    transport: new DefaultChatTransport({
      api: `${getApiBaseUrl()}/api/v1/projects/${props.projectId}/conversations/${props.conversationId}/chat`,
      headers: (): Record<string, string> => {
        const token = getStoredToken()
        return token ? { Authorization: `Bearer ${token}` } : {}
      },
    }),
    onFinish: ({ message }) => {
      if (!props.sandboxId && message.parts.some((part) => isToolUIPart(part))) {
        emit('sandbox-updated')
      }
    },
  })
}

async function scrollToBottom() {
  await nextTick()
  if (listRef.value) {
    listRef.value.scrollTop = listRef.value.scrollHeight
  }
}

watch(
  () => messages.value.map((m) => m.parts.length).join(','),
  () => {
    void scrollToBottom()
  },
)

onMounted(async () => {
  loadingHistory.value = true
  loadError.value = null
  try {
    const detail = await getConversation(props.projectId, props.conversationId)
    title.value = detail.title
    chat.value = buildChat(detail.ui_messages as unknown as UIMessage[])
    await scrollToBottom()
  } catch (e) {
    loadError.value = e instanceof ApiError ? e.message : '加载对话历史失败'
  } finally {
    loadingHistory.value = false
  }
})

async function handleSend() {
  const text = input.value.trim()
  if (!text || !chat.value || isBusy.value) return
  input.value = ''
  await chat.value.sendMessage({ text })
  await scrollToBottom()
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void handleSend()
  }
}

function handleStop() {
  void chat.value?.stop()
}

type MessagePart = UIMessage['parts'][number]

function isToolPart(part: MessagePart) {
  return isToolUIPart(part)
}

function toolDisplayName(part: MessagePart): string {
  if (!isToolUIPart(part)) return ''
  return getToolName(part)
}

function toolStateLabel(state: string): string {
  switch (state) {
    case 'input-streaming':
    case 'input-available':
      return '执行中'
    case 'output-available':
      return '已完成'
    case 'output-error':
      return '执行出错'
    default:
      return state
  }
}

function formatPayload(value: unknown): string {
  if (value === undefined || value === null) return ''
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}
</script>

<template>
  <section class="chat-panel">
    <header class="chat-header">
      <div>
        <h2>{{ title || '新对话' }}</h2>
        <span class="meta">
          项目：{{ projectName }} · 沙盒：{{ sandboxId ? sandboxId.slice(0, 8) : '未创建' }}
        </span>
      </div>
      <span v-if="isBusy" class="status-pill">思考中...</span>
    </header>

    <div ref="listRef" class="message-list">
      <p v-if="loadingHistory" class="empty-hint">加载历史对话中...</p>
      <p v-else-if="loadError" class="error-text">{{ loadError }}</p>
      <p v-else-if="messages.length === 0" class="empty-hint">
        提一个计算机网络问题，苏格拉底助教会一步步引导你思考
      </p>

      <div
        v-for="message in messages"
        :key="message.id"
        :class="['message-row', message.role === 'user' ? 'user' : 'assistant']"
      >
        <div class="bubble">
          <div class="role-label">{{ message.role === 'user' ? '我' : '苏格拉底助教' }}</div>
          <div class="parts-stack">
            <template v-for="(part, index) in message.parts" :key="`${message.id}-${index}`">
              <div v-if="part.type === 'text' && part.text" class="bubble-text">
                {{ part.text }}
              </div>
              <details
                v-else-if="isToolPart(part)"
                class="tool-card"
                :class="`state-${part.state}`"
              >
                <summary class="tool-summary">
                  <span class="tool-name">🛠 {{ toolDisplayName(part) }}</span>
                  <span class="tool-badge">{{ toolStateLabel(part.state) }}</span>
                </summary>
                <div class="tool-body">
                  <div v-if="'input' in part && part.input !== undefined" class="tool-section">
                    <div class="tool-section-title">输入</div>
                    <pre class="tool-pre">{{ formatPayload(part.input) }}</pre>
                  </div>
                  <div v-if="'output' in part && part.output !== undefined" class="tool-section">
                    <div class="tool-section-title">输出</div>
                    <pre class="tool-pre">{{ formatPayload(part.output) }}</pre>
                  </div>
                  <div v-if="'errorText' in part && part.errorText" class="tool-section">
                    <div class="tool-section-title">错误</div>
                    <pre class="tool-pre error">{{ part.errorText }}</pre>
                  </div>
                </div>
              </details>
            </template>
          </div>
        </div>
      </div>
    </div>

    <p v-if="chatError" class="error-bar">{{ chatError }}</p>

    <form class="composer" @submit.prevent="handleSend">
      <textarea
        v-model="input"
        rows="2"
        placeholder="输入你的问题或思考...（Enter 发送，Shift+Enter 换行）"
        :disabled="loadingHistory || !!loadError"
        @keydown="handleKeydown"
      />
      <button v-if="isBusy" class="stop-btn" type="button" @click="handleStop">停止</button>
      <button
        v-else
        class="send-btn"
        type="submit"
        :disabled="loadingHistory || !!loadError || !input.trim()"
      >
        发送
      </button>
    </form>
  </section>
</template>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 0;
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 24px;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}

.chat-header h2 {
  margin: 0 0 4px;
  font-size: 16px;
}

.meta {
  font-size: 12px;
  color: var(--text-muted);
}

.status-pill {
  font-size: 12px;
  color: var(--accent);
  background: #eff6ff;
  padding: 4px 10px;
  border-radius: 999px;
}

.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.empty-hint {
  margin: auto;
  color: var(--text-muted);
  font-size: 14px;
}

.error-text {
  margin: auto;
  color: var(--danger);
  font-size: 14px;
}

.message-row {
  display: flex;
}

.message-row.user {
  justify-content: flex-end;
}

.message-row.assistant {
  justify-content: flex-start;
}

.bubble {
  max-width: 72%;
  padding: 10px 14px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface);
}

.message-row.user .bubble {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}

.role-label {
  font-size: 11px;
  opacity: 0.7;
  margin-bottom: 4px;
}

.bubble-text {
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}

.parts-stack {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tool-card {
  border: 1px solid var(--border);
  border-radius: 8px;
  background: #f8fafc;
  font-size: 12px;
  overflow: hidden;
}

.tool-card.state-output-error {
  border-color: #fecaca;
  background: #fef2f2;
}

.tool-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 10px;
  cursor: pointer;
  user-select: none;
  font-weight: 500;
}

.tool-name {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.tool-badge {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #334155;
}

.tool-card.state-output-available .tool-badge {
  background: #dcfce7;
  color: #166534;
}

.tool-card.state-output-error .tool-badge {
  background: #fee2e2;
  color: #991b1b;
}

.tool-body {
  border-top: 1px solid var(--border);
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tool-section-title {
  font-size: 11px;
  color: var(--text-muted);
  margin-bottom: 4px;
}

.tool-pre {
  margin: 0;
  padding: 8px;
  border-radius: 6px;
  background: #0f172a;
  color: #e2e8f0;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  line-height: 1.5;
  overflow-x: auto;
  max-height: 240px;
  white-space: pre-wrap;
  word-break: break-word;
}

.tool-pre.error {
  background: #450a0a;
  color: #fecaca;
}

.error-bar {
  margin: 0;
  padding: 8px 24px;
  color: var(--danger);
  font-size: 13px;
  background: #fef2f2;
  border-top: 1px solid #fecaca;
}

.composer {
  display: flex;
  gap: 10px;
  padding: 14px 24px;
  border-top: 1px solid var(--border);
  background: var(--surface);
}

.composer textarea {
  flex: 1;
  resize: none;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
  font: inherit;
  font-size: 14px;
}

.send-btn,
.stop-btn {
  padding: 0 18px;
  border: none;
  border-radius: 10px;
  font-size: 14px;
  cursor: pointer;
  white-space: nowrap;
}

.send-btn {
  background: var(--accent);
  color: #fff;
}

.send-btn:hover:not(:disabled) {
  background: var(--accent-hover);
}

.send-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.stop-btn {
  background: var(--danger);
  color: #fff;
}
</style>
