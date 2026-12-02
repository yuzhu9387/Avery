/** A ready-to-paste MCP client config for a bot that connects with a token
 *  (the `.mcp.json` shape Claude Code and most clients read). */
export function mcpConfigSnippet(url: string, token: string): string {
  const config = {
    mcpServers: {
      avery: { type: 'http', url, headers: { Authorization: `Bearer ${token}` } },
    },
  }
  return JSON.stringify(config, null, 2)
}
