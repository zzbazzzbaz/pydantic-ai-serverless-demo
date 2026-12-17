import type { Project } from '@/types/project'
import { request } from './http'

export const listProjects = () => request<Project[]>('/api/v1/projects')

export const createProject = (name: string) =>
  request<Project>('/api/v1/projects', {
    method: 'POST',
    body: JSON.stringify({ name }),
  })

export const deleteProject = (projectId: string) =>
  request<void>(`/api/v1/projects/${projectId}`, { method: 'DELETE' })
