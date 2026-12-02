import { apiGet, apiSend } from './client'

/** Who is asking to connect, as the server describes it (see
 *  backend/app/schemas/oauth.py). `identity` says who vouches for the name:
 *  "published" — a metadata document on `publisher_host`; "self_declared" —
 *  the app registered and named itself. `redirect_host` is null for an app on
 *  this device (loopback or an app-specific link). */
export interface ClientDescription {
  client_name: string
  identity: 'published' | 'self_declared'
  publisher_host: string | null
  redirect_host: string | null
}

export interface ConnectRequest extends ClientDescription {
  expires_at: string
}

export interface Grant extends ClientDescription {
  id: number
  created_at: string
  last_used_at: string | null
}

const requestPath = (id: string) => `/oauth/requests/${encodeURIComponent(id)}`

export const getConnectRequest = (id: string) => apiGet<ConnectRequest>(requestPath(id))

export const approveConnect = (id: string) =>
  apiSend<{ redirect_url: string }>('POST', `${requestPath(id)}/approve`)

export const denyConnect = (id: string) =>
  apiSend<{ redirect_url: string }>('POST', `${requestPath(id)}/deny`)

export const listGrants = () => apiGet<Grant[]>('/oauth/grants')

export const disconnectGrant = (id: number) => apiSend<void>('DELETE', `/oauth/grants/${id}`)

/** Where MCP clients connect, or null when the remote server is off. */
export const getMcpInfo = () => apiGet<{ mcp_url: string | null }>('/oauth/info')
