import { afterEach, describe, expect, it, vi } from 'vitest'
import { createConversation, listConversations } from '@/api/conversations'
import { createProject, listProjects } from '@/api/projects'

describe('projects and conversations api', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('lists and creates projects', async () => {
    const project = {
      id: '11111111-1111-1111-1111-111111111111',
      name: 'TCP 实验室',
      sandbox_id: null,
      created_at: '2026-12-16T00:00:00Z',
      updated_at: '2026-12-16T00:00:00Z',
    }
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify([project]), { status: 200 })),
    )
    await expect(listProjects()).resolves.toEqual([project])

    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(project), { status: 201 })),
    )
    await expect(createProject('TCP 实验室')).resolves.toEqual(project)
  })

  it('lists and creates conversations scoped to a project', async () => {
    const projectId = '11111111-1111-1111-1111-111111111111'
    const payload = [
      {
        id: 'conv-1',
        project_id: projectId,
        title: 'TCP 滑动窗口',
        updated_at: '2026-12-16T00:00:00Z',
      },
    ]
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(payload), { status: 200 })),
    )
    await expect(listConversations(projectId)).resolves.toEqual(payload)

    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(payload[0]), { status: 201 })),
    )
    await expect(createConversation(projectId, 'TCP 滑动窗口')).resolves.toEqual(payload[0])
  })
})
