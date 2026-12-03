import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'

import { afterTaskCreated } from './useTasks'

describe('afterTaskCreated', () => {
  it('refreshes the calendar, so a task made from the week view appears there', () => {
    const client = new QueryClient()
    const spy = vi.spyOn(client, 'invalidateQueries')
    afterTaskCreated(client)
    const keys = spy.mock.calls.map(([filters]) => JSON.stringify(filters?.queryKey))
    expect(keys).toEqual(expect.arrayContaining(['["week"]', '["month"]', '["tasks"]', '["evaluate"]']))
  })
})
