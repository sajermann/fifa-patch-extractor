import { Link } from 'react-router-dom'
import { api } from '@/api/client'
import { BasketCheckVia } from '@/components/common/detail'
import { FontSwatches } from '@/components/common/FontPreview'
import { EquipmentImage } from '@/components/common/pictures'
import { SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import { TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useI18n } from '@/i18n'
import { usePageLabel } from '@/lib/back'
import { equipmentPath } from '@/lib/equipment'
import { FilterBar, FilterSelect, LIST_PAGE, Pager, ScrollTable, SearchInput, SortHead, useListState } from '@/lib/list'
import { useBasketOp, useList } from '@/state/queries'
import { BasketFilter } from './LeaguesPage'

const FILTERS = ['q', 'type', 'used', 'in_basket'] as const

/** The kit number and name fonts in the same table, as in the FIFA 14 Studio. */
export function FontsPage() {
  const { t } = useI18n()
  const title = t('nav.fonts')
  usePageLabel(title)
  const list = useListState(FILTERS)
  const { data, error, isFetching } = useList('fonts', list.request, api.fonts)
  const op = useBasketOp()
  const tree = useTreeOp()
  const sortState = { sort: list.sort, dir: list.dir, update: list.update, current: data?.sort ?? '', currentDir: data?.dir ?? '' }
  return (
    <div className={LIST_PAGE}>
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="text-sm text-muted-foreground">{t('fonts.description')}</p>
      </div>
      <FilterBar active={list.active} onClear={list.clear} loading={isFetching}>
        <SearchInput value={list.values.q} onChange={(q) => list.update({ q })} placeholder={t('fonts.search')} />
        <FilterSelect value={list.values.type} onChange={(type) => list.update({ type })} allLabel={t('fonts.typeAll')} options={[
          { value: 'number', label: t('fonts.typeNumber') },
          { value: 'name', label: t('fonts.typeName') },
        ]} />
        <FilterSelect value={list.values.used} onChange={(used) => list.update({ used })} allLabel={t('number_fonts.usedAny')} options={[
          { value: 'yes', label: t('number_fonts.usedYes') },
          { value: 'no', label: t('number_fonts.usedNo') },
        ]} />
        <BasketFilter value={list.values.in_basket} onChange={(in_basket) => list.update({ in_basket })} />
      </FilterBar>
      <ScrollTable loading={isFetching} empty={!data}>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <SelectAllHead
                rows={data?.items.map((row) => ({ ...row, id: row.basket_key })) ?? []}
                total={data?.total ?? 0}
                fetchIds={() => api.listIds('/api/fonts', list.request).then((result) => result.ids)}
                onPick={(ids, on) => tree.setMany(ids.map(String), on ? 'all' : 'none')}
              />
            </TableHead>
            <TableHead className="w-16" />
            <SortHead field="name" label={t('equipment.name')} state={sortState} className="w-full" />
            <SortHead field="kind" label={t('fonts.colType')} state={sortState} className="text-center" />
            <TableHead>{t('fonts.colColors')}</TableHead>
            <SortHead field="team_count" label={t('col.teams')} state={sortState} className="text-center" />
            <SortHead field="id" label={t('col.id')} state={sortState} className="text-center" />
          </TableRow>
        </TableHeader>
        <TableBody className={isFetching ? 'opacity-70' : undefined}>
          {data?.items.map((font) => {
            const name = font.name ?? t(`${font.kind}.itemName`, { code: font.id })
            return (
              <TableRow key={font.basket_key}>
                <TableCell>
                  <BasketCheckVia inside={font.in_basket} via={font.basket_via} onChange={(inside) => op.mutate({
                    op: inside ? 'add_equipment' : 'remove_equipment', args: { kind: font.kind, id: font.id },
                  })} />
                </TableCell>
                <TableCell>
                  <EquipmentImage kind={font.kind} code={font.id} size={128} alt={name} zoomLabel={t('equipment.zoom', { name })} className="h-7 w-14 rounded" />
                </TableCell>
                <TableCell data-grow>
                  <Link to={equipmentPath(font.kind, font.id)} className="font-medium underline-offset-4 hover:underline focus-visible:underline">{name}</Link>
                </TableCell>
                <TableCell className="text-center">{t(font.kind === 'number_fonts' ? 'fonts.typeNumber' : 'fonts.typeName')}</TableCell>
                <TableCell>{font.font_colors ? <FontSwatches colors={font.font_colors} /> : '—'}</TableCell>
                <TableCell className="text-center tabular-nums">{font.team_count || '—'}</TableCell>
                <TableCell className="text-center tabular-nums">{font.id}</TableCell>
              </TableRow>
            )
          })}
          {(error || data?.items.length === 0) && (
            <TableRow>
              <TableCell colSpan={7} className="py-10 text-center text-muted-foreground">{error?.message ?? t('list.empty')}</TableCell>
            </TableRow>
          )}
        </TableBody>
      </ScrollTable>
      {data && <Pager page={data.page} pages={data.pages} total={data.total} size={data.size} onPage={(page, size) => list.update({ page, ...(size ? { size } : {}) }, false)} />}
    </div>
  )
}
