import type { Project } from '@/types/project'
import { request } from './http'

export const listProjects = () => request<Project[]>('/api/projects')

export const createProject = (name: string) =>
  request<Project>('/api/projects', {
    method: 'POST',
    body: JSON.stringify({ name }),
  })

export const deleteProject = (projectId: string) =>
  request<void>(`/api/projects/${projectId}`, { method: 'DELETE' })
