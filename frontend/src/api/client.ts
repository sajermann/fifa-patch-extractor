import { hasMessage, translate } from '@/i18n'
import type {
  BasketCounts,
  BasketView,
  Config,
  ExportFile,
  ExportJob,
  MachineInfo,
  KitInfo,
  LeagueDetail,
  NationDetail,
  NationRow,
  StadiumDetail, StadiumSideline,
  StadiumRow, AdboardDetail, AdboardRow, FormationDetail, FormationRow, EquipmentKind, EquipmentRow,
  LeagueRow,
  Options,
  Page,
  PlayerDetail,
  PlayerRow,
  PreviewLook,
  Ref,
  SavedSelection,
  SourceStatus,
  Status,
  TeamDetail,
  TeamRow,
  TreeView,
  AppNotification,
  NewNotification,
  NotificationPage,
  NotificationQuery,
  NotificationSelection,
  EquipmentDetail,
  FontRow,
} from './types'

/** Error of the backend; `message` is in the interface language when the app knows its code. */
export class ApiError extends Error {
  status: number
  code?: string
  constructor(status: number, code: string | undefined, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': body instanceof Blob ? 'application/octet-stream' : 'application/json' },
      body: body === undefined ? undefined : body instanceof Blob ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'backend_unreachable', translate('apiError.backend_unreachable'))
  }
  if (!res.ok) {
    let detail: unknown = null
    try {
      detail = (await res.json()).detail
    } catch {
      /* not JSON */
    }
    const d = (detail && typeof detail === 'object' ? detail : {}) as { code?: string; detail?: string }
    const key = `apiError.${d.code}`
    const text = d.code && hasMessage(key) ? translate(key) : translate('apiError.status', { status: res.status })
    throw new ApiError(res.status, d.code, d.detail ? `${text} (${d.detail})` : text)
  }
  return (await res.json()) as T
}

const get = <T>(url: string) => request<T>('GET', url)
const post = <T>(url: string, body: unknown = {}) => request<T>('POST', url, body)

/** Query string of the set values only. */
export function query(params: Record<string, string | number | boolean | null | undefined>) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') q.set(k, String(v))
  const s = q.toString()
  return s ? `?${s}` : ''
}

export type ListParams = Record<string, string | number | undefined>

export const api = {
  status: () => get<Status>('/api/status'),
  loadSource: (path: string) => post<SourceStatus>('/api/source', { path }),
  forgetRecent: (path: string) => request<Config>('DELETE', `/api/source/recent${query({ path })}`),
  saveSettings: (fields: Partial<Config>) => request<Config>('PUT', '/api/settings', fields),
  /** One page of the notifications, newest first. */
  notifications: (q: NotificationQuery) => get<NotificationPage>(`/api/notifications${query({ ...q })}`),
  addNotification: (n: NewNotification) => post<AppNotification>('/api/notifications', n),
  /** Marks the selection read (read=false: unread again). */
  markNotifications: (sel: NotificationSelection, read = true) => post<{ changed: number; unread: number }>(`/api/notifications/read?read=${read}`, sel),
  deleteNotifications: (sel: NotificationSelection) => post<{ deleted: number; unread: number }>('/api/notifications/delete', sel),
  pickFolder: (initial?: string | null, title?: string) =>
    post<{ path: string | null }>('/api/dialog/folder', { initial, title }),

  stadiums: (p: ListParams) => get<Page<StadiumRow>>(`/api/stadiums${query(p)}`),
  adboards: (p: ListParams) => get<Page<AdboardRow>>(`/api/adboards${query(p)}`),
  formations: (p: ListParams) => get<Page<FormationRow>>(`/api/formations${query(p)}`),
  equipment: (kind: EquipmentKind, p: ListParams) => get<Page<EquipmentRow>>(`/api/equipment/${kind}${query(p)}`),
  fonts: (p: ListParams) => get<Page<FontRow>>(`/api/fonts${query(p)}`),
  equipmentDetail: (kind: EquipmentKind, id: number) => get<EquipmentDetail>(`/api/equipment/${kind}/${id}`),
  nations: (p: ListParams) => get<Page<NationRow>>(`/api/nations${query(p)}`),
  leagues: (p: ListParams) => get<Page<LeagueRow>>(`/api/leagues${query(p)}`),
  teams: (p: ListParams) => get<Page<TeamRow>>(`/api/teams${query(p)}`),
  players: (p: ListParams) => get<Page<PlayerRow>>(`/api/players${query(p)}`),
  options: () => get<Options>('/api/options'),
  lookup: (kind: 'stadiums' | 'nations' | 'leagues' | 'teams' | 'players', ids: number[]) =>
    get<Ref[]>(`/api/lookup${query({ kind, ids: ids.join(',') })}`),
  stadium: (id: number) => get<StadiumDetail>(`/api/stadiums/${id}`),
  /** Where the coaches stand and the substitutes sit. */
  stadiumSideline: (id: number) => get<StadiumSideline>(`/api/stadiums/${id}/sideline`),
  adboard: (name: string) => get<AdboardDetail>(`/api/adboards/${encodeURIComponent(name)}`),
  formation: (id: number) => get<FormationDetail>(`/api/formations/${id}`),
  nation: (id: number) => get<NationDetail>(`/api/nations/${id}`),
  league: (id: number) => get<LeagueDetail>(`/api/leagues/${id}`),
  team: (id: number) => get<TeamDetail>(`/api/teams/${id}`),
  /** The team's kits, read from the game's files: only the Kits tab asks for them. */
  teamKits: (id: number) => get<KitInfo[]>(`/api/teams/${id}/kits`),
  player: (id: number) => get<PlayerDetail>(`/api/players/${id}`),
  previewLook: (id: number) => get<PreviewLook>(`/api/preview/look/${id}`),

  basket: () => get<BasketView>('/api/basket'),
  tree: (key: string, inside = false) => get<TreeView>(`/api/tree${query({ key, inside: inside || undefined })}`),
  /** the ids of every row of a list that passes its filters (`path`: the list's address, as /api/players) */
  listIds: (path: string, p: ListParams) => get<{ ids: (number | string)[] }>(`${path}${query({ ...p, page: undefined, size: undefined, sort: undefined, dir: undefined, ids_only: 'true' })}`),
  basketOp: (op: string, args: Record<string, unknown> = {}) => post<BasketCounts>('/api/basket', { op, args }),

  selections: () => get<SavedSelection[]>('/api/selections'),
  saveSelection: (name: string) => post<SavedSelection>('/api/selections', { name }),
  loadSelection: (id: string) => post<BasketCounts & { other_game: boolean }>(`/api/selections/${id}/load`),
  /** Adds the selection of a downloaded file to the saved ones. */
  importSelection: (file: File) => request<SavedSelection>('POST', '/api/selections/import', file),
  deleteSelection: (id: string) => request<{ ok: boolean }>('DELETE', `/api/selections/${id}`),

  startExport: () => post<ExportJob>('/api/export'),
  exportJob: (id: string) => get<ExportJob>(`/api/export/${id}`),
  /** Asks the running export to stop: it writes nothing. */
  cancelExport: (id: string) => post<ExportJob>(`/api/export/${id}/cancel`),
  /** Cores and memory of this machine and the export's defaults. */
  machine: () => get<MachineInfo>('/api/machine'),
  exports: () => get<ExportFile[]>('/api/exports'),
  deleteExport: (name: string) => request<{ ok: boolean }>('DELETE', `/api/exports/${encodeURIComponent(name)}`),
  openExportsFolder: () => post<{ path: string }>('/api/exports/open-folder'),
}

export const selectionFileUrl = (id: string) => `/api/selections/${id}/file`
export const exportUrl = (name: string) => `/api/exports/${encodeURIComponent(name)}`
export const chantAudioUrl = (team: number, id: string, token: string) =>
  `/api/teams/${team}/chants/${encodeURIComponent(id)}/audio${query({ v: token })}`
