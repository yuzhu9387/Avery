import { apiGet, apiSend } from './client'

/** A hand-made agent token, for a bot that connects without a browser. The
 *  plaintext exists only in the create response (`IssuedAgentToken.token`). */
export interface AgentToken {
  id: number
  name: string
  workspace: string
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

export interface IssuedAgentToken extends AgentToken {
  token: string
}

export const listAgentTokens = () => apiGet<AgentToken[]>('/agent-tokens')

export const createAgentToken = (body: { name: string }) =>
  apiSend<IssuedAgentToken>('POST', '/agent-tokens', body)

export const revokeAgentToken = (id: number) => apiSend<void>('DELETE', `/agent-tokens/${id}`)
