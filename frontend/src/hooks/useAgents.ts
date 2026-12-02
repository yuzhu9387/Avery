import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { createAgentToken, listAgentTokens, revokeAgentToken } from '../api/agentTokens'
import { disconnectGrant, getMcpInfo, listGrants } from '../api/oauth'

export const qkAgentTokens = ['agent-tokens'] as const
export const qkGrants = ['oauth-grants'] as const
export const qkMcpInfo = ['mcp-info'] as const

export function useAgentTokens() {
  return useQuery({ queryKey: qkAgentTokens, queryFn: listAgentTokens })
}

export function useCreateAgentToken() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createAgentToken,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: qkAgentTokens }),
  })
}

export function useRevokeAgentToken() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: revokeAgentToken,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: qkAgentTokens }),
  })
}

export function useGrants() {
  return useQuery({ queryKey: qkGrants, queryFn: listGrants })
}

export function useDisconnectGrant() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: disconnectGrant,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: qkGrants }),
  })
}

export function useMcpInfo() {
  return useQuery({ queryKey: qkMcpInfo, queryFn: getMcpInfo, staleTime: Infinity })
}
