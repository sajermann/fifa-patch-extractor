import { Link } from 'react-router-dom'
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api } from '@/api/client'
import { SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import type { EquipmentKind } from '@/api/types'
import { BasketCheckVia } from '@/components/common/detail'
import { EquipmentImage } from '@/components/common/pictures'
import { useI18n, type MessageKey } from '@/i18n'
import { usePageLabel } from '@/lib/back'
import { equipmentNav, equipmentPath } from '@/lib/equipment'
import { FilterBar, FilterSelect, LIST_PAGE, Pager, ScrollTable, SearchInput, SortHead, useListState } from '@/lib/list'
import { useBasketOp, useList } from '@/state/queries'
import { BasketFilter } from './LeaguesPage'

const FILTERS = ['q', 'used', 'in_basket'] as const

/** The size of each kind's picture in the list (a boot and a font are wide, the others round-ish). */
const THUMB: Record<EquipmentKind, string> = {
  boots: 'h-7 w-14', gloves: 'size-8', balls: 'size-8', eyes: 'size-8 rounded-full', hair: 'size-9', beards: 'size-9',
  number_fonts: 'h-7 w-14 rounded', name_fonts: 'h-7 w-14 rounded',
}

/** The boots, goalkeeper gloves, balls, generic eyes, hair and beards or kit fonts of the game (same list as the
 * adboards): each with its picture, name, code and who uses it. One can go alone in the package. `switcher`: what
 * goes beside the filters (the fonts' type). */
export function EquipmentPage({ kind, switcher }: { kind: EquipmentKind; switcher?: React.ReactNode }) {
  const { t } = useI18n()
  const k = (key: string, vars?: Record<string, string | number>) => t(`${kind}.${key}` as MessageKey, vars)
  usePageLabel(t(`nav.${equipmentNav(kind)}` as MessageKey))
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
        {switcher}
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
            <SortHead field="wearers" label={k('wearers')} state={sortState} className="text-center" />
            <SortHead field="id" label={t('col.id')} state={sortState} className="text-center" />
          </TableRow>
        </TableHeader>
        <TableBody className={isFetching ? 'opacity-70' : undefined}>
          {data?.items.map((e) => {
            const name = e.name ?? k('itemName', { code: e.id })
            return (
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
                  <Link to={equipmentPath(kind, e.id)} className="font-medium underline-offset-4 hover:underline focus-visible:underline">
                    {name}
                  </Link>
                </TableCell>
                <TableCell className="text-center tabular-nums">{e.wearers || '—'}</TableCell>
                <TableCell className="text-center tabular-nums">{e.id}</TableCell>
              </TableRow>
            )
          })}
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
