<script setup lang="ts">
import { Chat } from '@ai-sdk/vue'
import {
  DefaultChatTransport,
  getToolName,
  isToolUIPart,
  lastAssistantMessageIsCompleteWithToolCalls,
  type ToolUIPart,
  type UIMessage,
} from 'ai'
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
const selectedQuizOptions = ref<Record<string, string>>({})
const revealedQuizHints = ref<Record<string, boolean>>({})

const messages = computed(() => chat.value?.messages ?? [])
const status = computed(() => chat.value?.status ?? 'ready')
const chatError = computed(() => chat.value?.error?.message ?? null)
const isBusy = computed(() => status.value === 'submitted' || status.value === 'streaming')

function buildChat(initialMessages: UIMessage[]): Chat<UIMessage> {
  return new Chat<UIMessage>({
    id: props.conversationId,
    messages: initialMessages,
    sendAutomaticallyWhen: lastAssistantMessageIsCompleteWithToolCalls,
    transport: new DefaultChatTransport({
      api: `${getApiBaseUrl()}/api/v1/projects/${props.projectId}/conversations/${props.conversationId}/chat`,
      headers: (): Record<string, string> => {
        const token = getStoredToken()
        return token ? { Authorization: `Bearer ${token}` } : {}
      },
    }),
    onFinish: ({ message }) => {
      if (
        !props.sandboxId &&
        message.parts.some(
          (part) => isToolUIPart(part) && getToolName(part) !== 'ask_understanding_quiz',
        )
      ) {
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

interface QuizInput {
  question: string
  options: string[]
  hint?: string | null
}

function isToolPart(part: MessagePart) {
  return isToolUIPart(part)
}

function isQuizPart(part: MessagePart): part is ToolUIPart {
  return isToolUIPart(part) && getToolName(part) === 'ask_understanding_quiz'
}

function parseQuizInput(part: MessagePart): QuizInput | null {
  if (!isToolUIPart(part) || !part.input || typeof part.input !== 'object') return null
  const raw = part.input as Record<string, unknown>
  if (typeof raw.question !== 'string' || !Array.isArray(raw.options)) return null
  const options = raw.options.filter((item): item is string => typeof item === 'string')
  const hint = typeof raw.hint === 'string' && raw.hint.trim() ? raw.hint : null
  return { question: raw.question, options, hint }
}

function isQuizPending(state: string): boolean {
  return state === 'input-available' || state === 'approval-requested'
}

function getQuizSubmittedAnswer(part: MessagePart): string | null {
  if (!isToolUIPart(part) || !('output' in part) || part.output === undefined) return null
  if (typeof part.output === 'string') return part.output
  if (typeof part.output === 'object' && part.output !== null && 'selected' in part.output) {
    const selected = (part.output as Record<string, unknown>).selected
    return typeof selected === 'string' ? selected : null
  }
  return null
}

function selectQuizOption(toolCallId: string, option: string) {
  selectedQuizOptions.value = { ...selectedQuizOptions.value, [toolCallId]: option }
}

function toggleQuizHint(toolCallId: string) {
  revealedQuizHints.value = {
    ...revealedQuizHints.value,
    [toolCallId]: !revealedQuizHints.value[toolCallId],
  }
}

async function submitQuizAnswer(toolCallId: string) {
  const selected = selectedQuizOptions.value[toolCallId]
  if (!selected || !chat.value || isBusy.value) return
  await chat.value.addToolOutput({
    tool: 'ask_understanding_quiz',
    toolCallId,
    output: { selected },
  })
  await scrollToBottom()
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
              <div
                v-else-if="isQuizPart(part) && parseQuizInput(part)"
                class="quiz-card"
                :class="{ answered: part.state === 'output-available' }"
              >
                <div class="quiz-header">
                  <span class="quiz-title">📝 理解测验</span>
                  <span class="quiz-badge">
                    {{
                      part.state === 'output-available'
                        ? '已作答'
                        : isQuizPending(part.state)
                          ? '待作答'
                          : '生成中...'
                    }}
                  </span>
                </div>
                <p class="quiz-question">{{ parseQuizInput(part)!.question }}</p>
                <div class="quiz-options">
                  <button
                    v-for="option in parseQuizInput(part)!.options"
                    :key="option"
                    type="button"
                    class="quiz-option"
                    :class="{
                      selected:
                        part.state === 'output-available'
                          ? getQuizSubmittedAnswer(part) === option
                          : selectedQuizOptions[part.toolCallId] === option,
                    }"
                    :disabled="!isQuizPending(part.state) || isBusy"
                    @click="selectQuizOption(part.toolCallId, option)"
                  >
                    {{ option }}
                  </button>
                </div>
                <div v-if="parseQuizInput(part)!.hint" class="quiz-hint-wrap">
                  <button
                    type="button"
                    class="hint-toggle"
                    @click="toggleQuizHint(part.toolCallId)"
                  >
                    {{ revealedQuizHints[part.toolCallId] ? '收起提示' : '查看提示' }}
                  </button>
                  <p v-if="revealedQuizHints[part.toolCallId]" class="quiz-hint">
                    💡 {{ parseQuizInput(part)!.hint }}
                  </p>
                </div>
                <div v-if="isQuizPending(part.state)" class="quiz-actions">
                  <button
                    type="button"
                    class="quiz-submit-btn"
                    :disabled="!selectedQuizOptions[part.toolCallId] || isBusy"
                    @click="submitQuizAnswer(part.toolCallId)"
                  >
                    提交答案
                  </button>
                </div>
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

.quiz-card {
  border: 1px solid #bfdbfe;
  border-radius: 10px;
  background: #eff6ff;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.quiz-card.answered {
  border-color: #bbf7d0;
  background: #f0fdf4;
}

.quiz-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.quiz-title {
  font-size: 13px;
  font-weight: 600;
  color: #1e3a8a;
}

.quiz-card.answered .quiz-title {
  color: #166534;
}

.quiz-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #dbeafe;
  color: #1d4ed8;
}

.quiz-card.answered .quiz-badge {
  background: #dcfce7;
  color: #166534;
}

.quiz-question {
  margin: 0;
  font-size: 14px;
  line-height: 1.5;
  color: #0f172a;
}

.quiz-options {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.quiz-option {
  text-align: left;
  padding: 8px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #fff;
  color: #0f172a;
  font-size: 13px;
  cursor: pointer;
  transition:
    border-color 0.15s,
    background 0.15s;
}

.quiz-option:hover:not(:disabled) {
  border-color: var(--accent);
}

.quiz-option.selected {
  border-color: var(--accent);
  background: #dbeafe;
  font-weight: 500;
}

.quiz-card.answered .quiz-option.selected {
  border-color: #16a34a;
  background: #dcfce7;
  color: #14532d;
}

.quiz-option:disabled {
  cursor: default;
  opacity: 0.85;
}

.quiz-hint-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.hint-toggle {
  align-self: flex-start;
  border: none;
  background: transparent;
  color: var(--accent);
  font-size: 12px;
  padding: 0;
  cursor: pointer;
}

.quiz-hint {
  margin: 0;
  font-size: 12px;
  color: #475569;
  background: #fff;
  border-radius: 6px;
  padding: 6px 10px;
}

.quiz-actions {
  display: flex;
  justify-content: flex-end;
}

.quiz-submit-btn {
  padding: 6px 14px;
  border: none;
  border-radius: 8px;
  background: var(--accent);
  color: #fff;
  font-size: 13px;
  cursor: pointer;
}

.quiz-submit-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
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
