import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type ListParams } from '@/api/client'
import type { BasketCounts, EquipmentKind, NotificationQuery } from '@/api/types'
import { toast } from '@/lib/notify'

/** How long the status is taken as it is: every part of a screen reads it, and each one asked for it again when it
 * appeared. Everything that changes it invalidates 'status' or stores the new counts; this only catches what changes
 * elsewhere (the backend started again, another tab). */
const STATUS_FRESH = 30_000

/** The backend status; polled while a game loads. */
export function useStatus() {
  return useQuery({
    queryKey: ['status'],
    queryFn: api.status,
    staleTime: STATUS_FRESH,
    refetchInterval: (q) => (q.state.data?.source.state === 'loading' ? 500 : false),
  })
}

/** The token of the loaded game: part of every query key and picture URL, so another game never mixes in. */
export function useToken() {
  return useStatus().data?.source.token ?? ''
}

export function useSourceReady() {
  const s = useStatus().data?.source
  return s?.state === 'ready'
}

export function useList<T>(kind: EquipmentKind | 'fonts' | 'adboards' | 'formations' | 'stadiums' | 'nations' | 'leagues' | 'teams' | 'players', params: ListParams, fetcher: (p: ListParams) => Promise<T>) {
  const token = useToken()
  return useQuery({ queryKey: [kind, token, params], queryFn: () => fetcher(params), placeholderData: keepPreviousData, enabled: !!token })
}

export function useOptions() {
  const token = useToken()
  return useQuery({ queryKey: ['options', token], queryFn: api.options, enabled: !!token, staleTime: Infinity })
}

export function useBasketView() {
  const token = useToken()
  return useQuery({ queryKey: ['basket', token], queryFn: api.basket })
}

/** A basket operation; every list, detail and count refreshes after it. */
export function useBasketOp() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ op, args }: { op: string; args?: Record<string, unknown> }) => api.basketOp(op, args),
    onSuccess: (counts: BasketCounts) => {
      qc.setQueryData(['status'], (s: unknown) => (s && typeof s === 'object' ? { ...s, basket: counts } : s))
      for (const key of ['boots', 'gloves', 'balls', 'eyes', 'hair', 'beards', 'number_fonts', 'name_fonts', 'fonts', 'adboards', 'formations', 'formation', 'stadiums', 'nations', 'leagues', 'teams', 'players', 'stadium', 'nation', 'league', 'team', 'player', 'basket', 'tree']) void qc.invalidateQueries({ queryKey: [key] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
}

// notification center: the screens show their own errors
export const useUnreadNotifications = () =>
  useQuery({ queryKey: ['notifications', 'unread'], queryFn: () => api.notifications({ state: 'unread', limit: 5 }) })

export const useNotificationPage = (q: NotificationQuery) =>
  useQuery({ queryKey: ['notifications', 'page', q], queryFn: () => api.notifications(q), placeholderData: keepPreviousData })
