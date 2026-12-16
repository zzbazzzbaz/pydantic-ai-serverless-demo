<script setup lang="ts">
import { ref } from 'vue'
import { login, register } from '@/api/auth'
import { ApiError } from '@/api/http'
import type { AuthTokenResponse } from '@/types/auth'

const emit = defineEmits<{ authenticated: [payload: AuthTokenResponse] }>()

const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const submitting = ref(false)
const error = ref<string | null>(null)

async function handleSubmit() {
  error.value = null
  submitting.value = true
  try {
    const result =
      mode.value === 'login'
        ? await login(username.value.trim(), password.value)
        : await register(username.value.trim(), password.value)
    emit('authenticated', result)
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '请求失败，请检查后端服务'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="auth-page">
    <form class="auth-card" @submit.prevent="handleSubmit">
      <h1>苏格拉底教学 Agent Demo</h1>
      <div class="mode-tabs">
        <button
          type="button"
          :class="['tab', { active: mode === 'login' }]"
          @click="mode = 'login'"
        >
          登录
        </button>
        <button
          type="button"
          :class="['tab', { active: mode === 'register' }]"
          @click="mode = 'register'"
        >
          注册
        </button>
      </div>

      <label class="field">
        <span>用户名</span>
        <input v-model="username" type="text" required minlength="2" maxlength="64" />
      </label>

      <label class="field">
        <span>密码</span>
        <input v-model="password" type="password" required minlength="6" maxlength="128" />
      </label>

      <p v-if="error" class="error-text">{{ error }}</p>

      <button class="submit-btn" type="submit" :disabled="submitting">
        {{ submitting ? '提交中...' : mode === 'login' ? '登录' : '注册并登录' }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.auth-page {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.auth-card {
  width: 100%;
  max-width: 360px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.auth-card h1 {
  margin: 0;
  font-size: 18px;
  text-align: center;
}

.mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.tab {
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg);
  cursor: pointer;
}

.tab.active {
  background: #eff6ff;
  border-color: var(--accent);
  color: var(--accent);
  font-weight: 500;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}

.field input {
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 14px;
}

.submit-btn {
  background: var(--accent);
  color: #fff;
  border: none;
  border-radius: 8px;
  padding: 10px;
  font-size: 14px;
  cursor: pointer;
}

.submit-btn:hover:not(:disabled) {
  background: var(--accent-hover);
}

.submit-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.error-text {
  margin: 0;
  color: var(--danger);
  font-size: 13px;
}
</style>
