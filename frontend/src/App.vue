<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { fetchMe } from '@/api/auth'
import { createConversation, deleteConversation, listConversations } from '@/api/conversations'
import { ApiError, getStoredToken, setStoredToken } from '@/api/http'
import { createProject, deleteProject, listProjects } from '@/api/projects'
import AuthPanel from '@/components/AuthPanel.vue'
import ChatPanel from '@/components/ChatPanel.vue'
import type { AuthTokenResponse, User } from '@/types/auth'
import type { ConversationSummary } from '@/types/conversation'
import type { Project } from '@/types/project'

const user = ref<User | null>(null)
const projects = ref<Project[]>([])
const activeProjectId = ref<string | null>(null)
const newProjectName = ref('')
const conversations = ref<ConversationSummary[]>([])
const activeConversationId = ref<string | null>(null)
const error = ref<string | null>(null)
const loading = ref(false)

const activeProject = computed(
  () => projects.value.find((item) => item.id === activeProjectId.value) ?? null,
)

async function loadProjects() {
  loading.value = true
  error.value = null
  try {
    projects.value = await listProjects()
    if (!activeProjectId.value || !projects.value.some((p) => p.id === activeProjectId.value)) {
      activeProjectId.value = projects.value[0]?.id ?? null
    }
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '加载项目失败'
  } finally {
    loading.value = false
  }
}

async function refreshProjects() {
  try {
    projects.value = await listProjects()
  } catch {
    // keep current list on silent refresh failure
  }
}

async function loadConversations(projectId: string) {
  error.value = null
  try {
    conversations.value = await listConversations(projectId)
    activeConversationId.value = conversations.value[0]?.id ?? null
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '加载会话失败'
  }
}

watch(activeProjectId, (projectId) => {
  conversations.value = []
  activeConversationId.value = null
  if (projectId) {
    void loadConversations(projectId)
  }
})

async function handleAuthenticated(payload: AuthTokenResponse) {
  setStoredToken(payload.access_token)
  user.value = payload.user
  await loadProjects()
}

function handleLogout() {
  setStoredToken(null)
  user.value = null
  projects.value = []
  activeProjectId.value = null
  conversations.value = []
  activeConversationId.value = null
}

async function handleCreateProject() {
  const name = newProjectName.value.trim()
  if (!name) return
  error.value = null
  try {
    const created = await createProject(name)
    projects.value.unshift(created)
    activeProjectId.value = created.id
    newProjectName.value = ''
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '创建项目失败'
  }
}

async function handleDeleteProject(projectId: string) {
  error.value = null
  try {
    await deleteProject(projectId)
    projects.value = projects.value.filter((item) => item.id !== projectId)
    if (activeProjectId.value === projectId) {
      activeProjectId.value = projects.value[0]?.id ?? null
    }
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '删除项目失败'
  }
}

async function handleCreateConversation() {
  if (!activeProjectId.value) return
  error.value = null
  try {
    const created = await createConversation(activeProjectId.value)
    conversations.value.unshift(created)
    activeConversationId.value = created.id
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '创建会话失败'
  }
}

async function handleDeleteConversation(conversationId: string) {
  if (!activeProjectId.value) return
  error.value = null
  try {
    await deleteConversation(activeProjectId.value, conversationId)
    conversations.value = conversations.value.filter((item) => item.id !== conversationId)
    if (activeConversationId.value === conversationId) {
      activeConversationId.value = conversations.value[0]?.id ?? null
    }
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '删除会话失败'
  }
}

onMounted(async () => {
  if (!getStoredToken()) return
  try {
    user.value = await fetchMe()
    await loadProjects()
  } catch {
    setStoredToken(null)
  }
})
</script>

<template>
  <AuthPanel v-if="!user" @authenticated="handleAuthenticated" />

  <div v-else class="layout">
    <aside class="sidebar">
      <div class="user-bar">
        <span class="username">{{ user.username }}</span>
        <button class="ghost-btn" @click="handleLogout">退出</button>
      </div>

      <section class="panel-section">
        <div class="section-header">
          <h2>项目（按项目隔离沙盒）</h2>
        </div>
        <form class="inline-form" @submit.prevent="handleCreateProject">
          <input v-model="newProjectName" placeholder="新建项目名..." maxlength="120" />
          <button class="primary-btn" type="submit">新建</button>
        </form>
        <ul class="item-list">
          <li
            v-for="project in projects"
            :key="project.id"
            :class="['list-item', { active: project.id === activeProjectId }]"
            @click="activeProjectId = project.id"
          >
            <div class="item-meta">
              <span class="item-title">{{ project.name }}</span>
              <span class="sandbox-tag">
                {{ project.sandbox_id ? `沙盒: ${project.sandbox_id.slice(0, 8)}` : '未创建沙盒' }}
              </span>
            </div>
            <button class="delete-btn" @click.stop="handleDeleteProject(project.id)">×</button>
          </li>
        </ul>
      </section>

      <section v-if="activeProject" class="panel-section conv-section">
        <div class="section-header">
          <h2>项目会话</h2>
          <button class="primary-btn" @click="handleCreateConversation">+ 新会话</button>
        </div>
        <ul class="item-list">
          <li
            v-for="conv in conversations"
            :key="conv.id"
            :class="['list-item', { active: conv.id === activeConversationId }]"
            @click="activeConversationId = conv.id"
          >
            <span class="item-title">{{ conv.title }}</span>
            <button class="delete-btn" @click.stop="handleDeleteConversation(conv.id)">×</button>
          </li>
        </ul>
      </section>

      <p v-if="error" class="error-banner">{{ error }}</p>
      <p v-else-if="loading" class="muted">加载中...</p>
    </aside>

    <main class="workspace">
      <ChatPanel
        v-if="activeProject && activeConversationId"
        :key="`${activeProject.id}:${activeConversationId}`"
        :project-id="activeProject.id"
        :project-name="activeProject.name"
        :sandbox-id="activeProject.sandbox_id"
        :conversation-id="activeConversationId"
        @sandbox-updated="refreshProjects"
      />
      <div v-else-if="activeProject" class="placeholder">
        <h2>{{ activeProject.name }}</h2>
        <p class="muted">点击左侧「+ 新会话」在该项目下创建第一条对话</p>
      </div>
      <div v-else class="placeholder">
        <h2>还没有项目</h2>
        <p class="muted">在左侧新建一个项目，该项目下的所有会话将共享同一个云端沙盒</p>
      </div>
    </main>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 300px 1fr;
  height: 100%;
}

.sidebar {
  border-right: 1px solid var(--border);
  background: var(--surface);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow-y: auto;
}

.user-bar,
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.username {
  font-weight: 600;
  font-size: 14px;
}

.panel-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.conv-section {
  border-top: 1px solid var(--border);
  padding-top: 12px;
}

.section-header h2 {
  font-size: 13px;
  color: var(--text-muted);
  margin: 0;
}

.inline-form {
  display: flex;
  gap: 6px;
}

.inline-form input {
  flex: 1;
  min-width: 0;
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 13px;
}

.primary-btn {
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
}

.primary-btn:hover {
  background: var(--accent-hover);
}

.ghost-btn {
  background: transparent;
  color: var(--text-muted);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  cursor: pointer;
}

.item-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.list-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 8px;
  cursor: pointer;
  gap: 8px;
}

.list-item:hover {
  background: var(--bg);
}

.list-item.active {
  background: #eff6ff;
  color: var(--accent);
  font-weight: 500;
}

.item-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.item-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}

.sandbox-tag {
  font-size: 11px;
  color: var(--text-muted);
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
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.placeholder {
  text-align: center;
  padding: 32px;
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
