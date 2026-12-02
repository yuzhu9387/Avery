import { describe, expect, it } from 'vitest'

import { mcpConfigSnippet } from './mcpSnippet'

describe('mcpConfigSnippet', () => {
  it('is JSON naming the URL and the bearer token', () => {
    const snippet = mcpConfigSnippet('https://avery.example/mcp', 'tok-123')
    const parsed = JSON.parse(snippet)
    expect(parsed.mcpServers.avery.type).toBe('http')
    expect(parsed.mcpServers.avery.url).toBe('https://avery.example/mcp')
    expect(parsed.mcpServers.avery.headers.Authorization).toBe('Bearer tok-123')
  })

  it('is pretty-printed for pasting into a config file', () => {
    expect(mcpConfigSnippet('u', 't').split('\n').length).toBeGreaterThan(5)
  })
})
