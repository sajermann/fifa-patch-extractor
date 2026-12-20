import { Link } from 'react-router-dom'
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api } from '@/api/client'
import { SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import { Badge, BasketCheckVia, ViaNote } from '@/components/common/detail'
import { AdboardImage } from '@/components/common/pictures'
import { useI18n } from '@/i18n'
import { usePageLabel } from '@/lib/back'
import { FilterBar, FilterSelect, LIST_PAGE, Pager, ScrollTable, SearchInput, SortHead, useListState } from '@/lib/list'
import { useBasketOp, useList } from '@/state/queries'
import { BasketFilter } from './LeaguesPage'

const FILTERS = ['q', 'kind', 'in_basket'] as const

/** The advertising boards of the game (same list as the stadiums): its own boards and the ones a patch's stadium
 * script names after a team, a tournament or a stadium. A board can go alone in the package. */
export function AdboardsPage() {
  const { t } = useI18n()
  usePageLabel(t('nav.adboards'))
  const list = useListState(FILTERS)
  const { data, isFetching } = useList('adboards', list.request, api.adboards)
  const op = useBasketOp()
  const tree = useTreeOp()
  const sortState = { sort: list.sort, dir: list.dir, update: list.update, current: data?.sort ?? '', currentDir: data?.dir ?? '' }
  // a patch board's team or league: a link when the game has it, its id when not, "any" for 0; a game board has none
  const named = (id: number | null, name: string | null, path: string, specific: boolean) =>
    !specific ? (
      <span className="text-muted-foreground">—</span>
    ) : id === null ? (
      <span className="text-muted-foreground">{t('adboards.any')}</span>
    ) : name ? (
      <Link to={`${path}/${id}`} className="underline-offset-4 hover:underline focus-visible:underline">
        {name}
      </Link>
    ) : (
      <span className="tabular-nums text-muted-foreground">{id}</span>
    )
  return (
    <div className={LIST_PAGE}>
      <div>
        <h1 className="text-2xl font-semibold">{t('adboards.title')}</h1>
        <p className="text-sm text-muted-foreground">{t('adboards.subtitle')}</p>
      </div>
      <FilterBar active={list.active} onClear={list.clear} loading={isFetching}>
        <SearchInput value={list.values.q} onChange={(v) => list.update({ q: v })} placeholder={t('adboards.search')} />
        <FilterSelect
          value={list.values.kind}
          onChange={(v) => list.update({ kind: v })}
          allLabel={t('adboards.kindAll')}
          options={[
            { value: 'game', label: t('adboards.kindGame') },
            { value: 'specific', label: t('adboards.kindSpecific') },
          ]}
        />
        <BasketFilter value={list.values.in_basket} onChange={(v) => list.update({ in_basket: v })} />
      </FilterBar>
      <ScrollTable loading={isFetching} empty={!data}>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <SelectAllHead rows={data?.items ?? []} total={data?.total ?? 0} fetchIds={() => api.listIds('/api/adboards', list.request).then((r) => r.ids)} onPick={(ids, on) => tree.setMany(ids.map((i) => `adboard:${i}`), on ? 'all' : 'none')} />
            </TableHead>
            <TableHead className="w-12" />
            <SortHead field="id" label={t('adboards.file')} state={sortState} />
            <SortHead field="kind" label={t('adboards.kind')} state={sortState} className="text-center" />
            <SortHead field="team" label={t('col.teams')} state={sortState} />
            <SortHead field="league" label={t('col.leagues')} state={sortState} />
          </TableRow>
        </TableHeader>
        <TableBody className={isFetching ? 'opacity-70' : undefined}>
          {data?.items.map((b) => (
            <TableRow key={b.id}>
              <TableCell>
                <BasketCheckVia
                  inside={b.in_basket}
                  via={b.basket_via}
                  onChange={(v) => op.mutate({ op: v ? 'add_adboard' : 'remove_adboard', args: { id: b.id } })}
                />
              </TableCell>
              <TableCell>
                <AdboardImage name={b.id} size={64} className="aspect-[1/2] w-5 rounded border object-cover" />
              </TableCell>
              <TableCell data-grow>
                <Link to={`/adboards/${encodeURIComponent(b.id)}`} className="font-medium text-foreground underline-offset-4 hover:underline focus-visible:underline">
                  {b.id}
                </Link>
                <ViaNote via={b.basket_via} />
              </TableCell>
              <TableCell className="text-center">
                <Badge>{b.kind === 'game' ? t('adboards.kindGame') : t('adboards.kindSpecific')}</Badge>
              </TableCell>
              <TableCell>{named(b.team_id, b.team, '/teams', b.kind === 'specific')}</TableCell>
              <TableCell>{named(b.tournament, b.league, '/leagues', b.kind === 'specific')}</TableCell>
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
