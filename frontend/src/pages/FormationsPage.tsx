import { Link } from 'react-router-dom'
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api } from '@/api/client'
import { SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import { Badge, BasketCheckVia } from '@/components/common/detail'
import { useI18n } from '@/i18n'
import { usePageLabel } from '@/lib/back'
import { FilterBar, FilterSelect, LIST_PAGE, Pager, ScrollTable, SearchInput, SortHead, useListState } from '@/lib/list'
import { useBasketOp, useList } from '@/state/queries'
import { BasketFilter } from './LeaguesPage'

const FILTERS = ['q', 'kind', 'used', 'in_basket'] as const

/** Every row of the game's formations table, laid out as the FIFA 14 Studio's Formations list (name, positions,
 * teams, ID), with the extractor's basket checkbox: the shared ones (team -1) and each team's own. A formation can go
 * alone in the package. */
export function FormationsPage() {
  const { t } = useI18n()
  const origin = t('nav.formations')
  usePageLabel(origin)
  const list = useListState(FILTERS)
  const { data, isFetching } = useList('formations', list.request, api.formations)
  const op = useBasketOp()
  const tree = useTreeOp()
  const sortState = { sort: list.sort, dir: list.dir, update: list.update, current: data?.sort ?? '', currentDir: data?.dir ?? '' }
  return (
    <div className={LIST_PAGE}>
      <div>
        <h1 className="text-2xl font-semibold">{t('formations.title')}</h1>
        <p className="text-sm text-muted-foreground">{t('formations.subtitle')}</p>
      </div>
      <FilterBar active={list.active} onClear={list.clear} loading={isFetching}>
        <SearchInput value={list.values.q} onChange={(v) => list.update({ q: v })} placeholder={t('formations.search')} />
        <FilterSelect
          value={list.values.kind}
          onChange={(v) => list.update({ kind: v })}
          allLabel={t('formations.kindAll')}
          options={[
            { value: 'shared', label: t('formations.kindShared') },
            { value: 'team', label: t('formations.kindTeam') },
          ]}
        />
        <FilterSelect
          value={list.values.used}
          onChange={(v) => list.update({ used: v })}
          allLabel={t('formations.usedAny')}
          options={[
            { value: 'yes', label: t('formations.usedYes') },
            { value: 'no', label: t('formations.usedNo') },
          ]}
        />
        <BasketFilter value={list.values.in_basket} onChange={(v) => list.update({ in_basket: v })} />
      </FilterBar>
      <ScrollTable loading={isFetching} empty={!data}>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <SelectAllHead
                rows={data?.items ?? []}
                total={data?.total ?? 0}
                fetchIds={() => api.listIds('/api/formations', list.request).then((r) => r.ids)}
                onPick={(ids, on) => tree.setMany(ids.map((i) => `oneformation:${i}`), on ? 'all' : 'none')}
              />
            </TableHead>
            <SortHead field="name" label={t('col.name')} state={sortState} />
            <TableHead className="w-full">{t('formations.colPositions')}</TableHead>
            <SortHead field="team" label={t('formations.colOwner')} state={sortState} />
            <SortHead field="team_count" label={t('formations.colTeams')} state={sortState} className="text-center" />
            <SortHead field="id" label={t('col.id')} state={sortState} className="text-center" />
          </TableRow>
        </TableHeader>
        <TableBody className={isFetching ? 'opacity-70' : undefined}>
          {data?.items.map((f) => (
            <TableRow key={f.id}>
              <TableCell>
                <BasketCheckVia
                  inside={f.in_basket}
                  via={null}
                  onChange={(v) => op.mutate({ op: v ? 'add_formation' : 'remove_formation', args: { id: f.id } })}
                />
              </TableCell>
              <TableCell className="whitespace-nowrap">
                <span className="flex items-center gap-2">
                  <Link to={`/formations/${f.id}`} className="font-medium text-foreground underline-offset-4 hover:underline focus-visible:underline">
                    {f.name}
                  </Link>
                  {f.shared && <Badge>{t('formations.shared')}</Badge>}
                </span>
              </TableCell>
              <TableCell data-grow className="text-muted-foreground">
                {f.position_names.slice(1).join(' ')}
              </TableCell>
              <TableCell className="whitespace-nowrap">
                {f.team_id !== null && f.team ? (
                  <Link to={`/teams/${f.team_id}`} state={{ origin }} className="underline-offset-4 hover:underline focus-visible:underline">
                    {f.team}
                  </Link>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </TableCell>
              <TableCell className="text-center tabular-nums">{f.team_count || '—'}</TableCell>
              <TableCell className="text-center tabular-nums">{f.id}</TableCell>
            </TableRow>
          ))}
          {data && data.items.length === 0 && (
            <TableRow>
              <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                {t('list.empty')}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </ScrollTable>
      {data && <Pager page={data.page} pages={data.pages} total={data.total} size={data.size} onPage={(page, size) => list.update({ page, ...(size ? { size } : {}) }, false)} />}
    </div>
  )
}
