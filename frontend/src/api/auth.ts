import type { AuthTokenResponse, User } from '@/types/auth'
import { request } from './http'

export const register = (username: string, password: string) =>
  request<AuthTokenResponse>('/api/v1/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })

export const login = (username: string, password: string) =>
  request<AuthTokenResponse>('/api/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })

export const fetchMe = () => request<User>('/api/v1/auth/me')
