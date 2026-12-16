import { afterEach, describe, expect, it, vi } from 'vitest'
import { createConversation, listConversations } from '@/api/conversations'

describe('conversations api', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('lists conversations', async () => {
    const payload = [
      {
        id: '11111111-1111-1111-1111-111111111111',
        title: 'TCP 滑动窗口',
        sandbox_id: null,
        created_at: '2026-12-16T00:00:00Z',
        updated_at: '2026-12-16T00:00:00Z',
      },
    ]
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(payload), { status: 200 })),
    )
    await expect(listConversations()).resolves.toEqual(payload)
  })

  it('creates conversation', async () => {
    const payload = {
      id: '22222222-2222-2222-2222-222222222222',
      title: '新对话',
      sandbox_id: null,
      created_at: '2026-12-16T00:00:00Z',
      updated_at: '2026-12-16T00:00:00Z',
    }
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(payload), { status: 201 })),
    )
    await expect(createConversation()).resolves.toEqual(payload)
  })
})
