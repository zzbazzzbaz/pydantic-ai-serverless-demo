<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { createConversation, deleteConversation, listConversations } from '@/api/conversations'
import { ApiError } from '@/api/http'
import type { ConversationSummary } from '@/types/conversation'

const conversations = ref<ConversationSummary[]>([])
const activeId = ref<string | null>(null)
const error = ref<string | null>(null)
const loading = ref(false)

async function refresh() {
  loading.value = true
  error.value = null
  try {
    conversations.value = await listConversations()
    if (!activeId.value && conversations.value.length > 0) {
      activeId.value = conversations.value[0].id
    }
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '加载会话列表失败'
  } finally {
    loading.value = false
  }
}

async function handleCreate() {
  error.value = null
  try {
    const created = await createConversation()
    conversations.value.unshift(created)
    activeId.value = created.id
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '创建会话失败'
  }
}

async function handleDelete(id: string) {
  error.value = null
  try {
    await deleteConversation(id)
    conversations.value = conversations.value.filter((item) => item.id !== id)
    if (activeId.value === id) {
      activeId.value = conversations.value[0]?.id ?? null
    }
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '删除会话失败'
  }
}

onMounted(refresh)
</script>

<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="sidebar-header">
        <h1>苏格拉底 Demo</h1>
        <button class="primary-btn" @click="handleCreate">+ 新对话</button>
      </div>
      <p v-if="error" class="error-banner">{{ error }}</p>
      <p v-else-if="loading" class="muted">加载中...</p>
      <ul class="conv-list">
        <li
          v-for="item in conversations"
          :key="item.id"
          :class="['conv-item', { active: item.id === activeId }]"
          @click="activeId = item.id"
        >
          <span class="conv-title">{{ item.title }}</span>
          <button class="delete-btn" @click.stop="handleDelete(item.id)">×</button>
        </li>
      </ul>
    </aside>

    <main class="workspace">
      <div v-if="activeId" class="placeholder">
        <h2>当前会话：{{ activeId }}</h2>
        <p class="muted">M2 阶段将在这里接入 @ai-sdk/vue 的 Chat 流式对话组件</p>
      </div>
      <div v-else class="placeholder">
        <h2>还没有会话</h2>
        <p class="muted">点击左侧「+ 新对话」创建第一条会话</p>
      </div>
    </main>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 260px 1fr;
  height: 100%;
}

.sidebar {
  border-right: 1px solid var(--border);
  background: var(--surface);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.sidebar-header h1 {
  font-size: 16px;
  margin: 0;
}

.primary-btn {
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}

.primary-btn:hover {
  background: var(--accent-hover);
}

.conv-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  overflow-y: auto;
}

.conv-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 8px;
  cursor: pointer;
}

.conv-item:hover {
  background: var(--bg);
}

.conv-item.active {
  background: #eff6ff;
  color: var(--accent);
  font-weight: 500;
}

.conv-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.delete-btn {
  border: none;
  background: transparent;
  color: var(--text-muted);
  font-size: 16px;
  cursor: pointer;
  padding: 0 4px;
}

.delete-btn:hover {
  color: var(--danger);
}

.workspace {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px;
}

.placeholder {
  text-align: center;
}

.muted {
  color: var(--text-muted);
  font-size: 14px;
}

.error-banner {
  color: var(--danger);
  font-size: 13px;
  margin: 0;
}
</style>
