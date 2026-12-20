import { Link } from 'react-router-dom'
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api } from '@/api/client'
import { SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import type { EquipmentKind } from '@/api/types'
import { BasketCheckVia, ViaNote } from '@/components/common/detail'
import { EquipmentImage } from '@/components/common/pictures'
import { useI18n, type MessageKey } from '@/i18n'
import { usePageLabel } from '@/lib/back'
import { FilterBar, FilterSelect, LIST_PAGE, Pager, ScrollTable, SearchInput, SortHead, useListState } from '@/lib/list'
import { useBasketOp, useList } from '@/state/queries'
import { BasketFilter } from './LeaguesPage'

const FILTERS = ['q', 'used', 'in_basket'] as const

/** The size of each kind's picture in the list (a boot is wide, a glove and a ball are round-ish). */
const THUMB: Record<EquipmentKind, string> = { boots: 'h-7 w-14', gloves: 'size-8', balls: 'size-8' }

/** The boots, goalkeeper gloves or balls of the game (same list as the adboards): each with its picture, name, code
 * and who uses it. One can go alone in the package. */
export function EquipmentPage({ kind }: { kind: EquipmentKind }) {
  const { t } = useI18n()
  const boots = kind === 'boots'
  const k = (key: string, vars?: Record<string, string | number>) => t(`${kind}.${key}` as MessageKey, vars)
  usePageLabel(t(`nav.${kind}` as MessageKey))
  const list = useListState(FILTERS)
  const { data, isFetching } = useList(kind, list.request, (p) => api.equipment(kind, p))
  const op = useBasketOp()
  const tree = useTreeOp()
  const sortState = { sort: list.sort, dir: list.dir, update: list.update, current: data?.sort ?? '', currentDir: data?.dir ?? '' }
  return (
    <div className={LIST_PAGE}>
      <div>
        <h1 className="text-2xl font-semibold">{k('title')}</h1>
        <p className="text-sm text-muted-foreground">{k('subtitle')}</p>
      </div>
      <FilterBar active={list.active} onClear={list.clear} loading={isFetching}>
        <SearchInput value={list.values.q} onChange={(v) => list.update({ q: v })} placeholder={k('search')} />
        <FilterSelect
          value={list.values.used}
          onChange={(v) => list.update({ used: v })}
          allLabel={k('usedAny')}
          options={[
            { value: 'yes', label: k('usedYes') },
            { value: 'no', label: k('usedNo') },
          ]}
        />
        <BasketFilter value={list.values.in_basket} onChange={(v) => list.update({ in_basket: v })} />
      </FilterBar>
      <ScrollTable loading={isFetching} empty={!data}>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <SelectAllHead rows={data?.items ?? []} total={data?.total ?? 0} fetchIds={() => api.listIds(`/api/equipment/${kind}`, list.request).then((r) => r.ids)} onPick={(ids, on) => tree.setMany(ids.map((i) => `gear:${kind}:${i}`), on ? 'all' : 'none')} />
            </TableHead>
            <TableHead className="w-16" />
            <SortHead field="name" label={t('equipment.name')} state={sortState} />
            {!boots && <SortHead field="id" label={t('equipment.code')} state={sortState} className="text-center" />}
            <SortHead field="wearers" label={k('wearers')} state={sortState} className="text-center" />
            {boots && <SortHead field="id" label={t('col.id')} state={sortState} className="text-center" />}
          </TableRow>
        </TableHeader>
        <TableBody className={isFetching ? 'opacity-70' : undefined}>
          {data?.items.map((e) => (
            <TableRow key={e.id}>
              <TableCell>
                <BasketCheckVia
                  inside={e.in_basket}
                  via={e.basket_via}
                  onChange={(v) => op.mutate({ op: v ? 'add_equipment' : 'remove_equipment', args: { kind, id: e.id } })}
                />
              </TableCell>
              <TableCell>
                <EquipmentImage kind={kind} code={e.id} size={128} className={`${THUMB[kind]} object-contain`} />
              </TableCell>
              <TableCell data-grow>
                {boots ? (
                  <Link to={`/boots/${e.id}`} className="font-medium underline-offset-4 hover:underline focus-visible:underline">
                    {e.name ?? t('equipment.unnamed', { code: e.id })}
                  </Link>
                ) : (
                  <>
                    <span className={e.name ? 'font-medium' : 'font-medium text-muted-foreground'}>
                      {e.name ?? t('equipment.unnamed', { code: e.id })}
                    </span>
                    <ViaNote via={e.basket_via} />
                  </>
                )}
              </TableCell>
              {!boots && <TableCell className="text-center tabular-nums">{e.id}</TableCell>}
              <TableCell className="text-center tabular-nums">{e.wearers || '—'}</TableCell>
              {boots && <TableCell className="text-center tabular-nums">{e.id}</TableCell>}
            </TableRow>
          ))}
          {data && data.items.length === 0 && (
            <TableRow>
              <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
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
