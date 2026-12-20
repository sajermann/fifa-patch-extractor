import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '@/api/client'
import { Badge, BasketButton, Section } from '@/components/common/detail'
import { FormationPitch, SLOTS } from '@/components/common/FormationPitch'
import { Crest } from '@/components/common/pictures'
import { RowSelect, SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useI18n, type MessageKey } from '@/i18n'
import { BackButton, usePageLabel } from '@/lib/back'
import { cn } from '@/lib/utils'
import { useBasketOp, useToken } from '@/state/queries'

// the game's "work rate" of a slot (attackingrole_<i> / defensiverole_<i>): 0 medium, 1 low, 2 high, 3 default
// (as the FIFA 14 Studio's formation screen)
const ROLES: [number, MessageKey][] = [
  [3, 'formations.role3'],
  [1, 'formations.role1'],
  [0, 'formations.role0'],
  [2, 'formations.role2'],
]
const ATTACK_ARROWS = ['—', '↑', '↗', '→', '↘', '↓']
const DEFENSE_ARROWS = ['—', '↑', '↖', '←', '↙', '↓']

/** A select that only shows the value (the formation is read only here), as the Studio shows a game formation. */
function SmallSelect({ value, options }: { value: number; options: [number, string][] }) {
  return (
    <Select value={String(value)} disabled>
      <SelectTrigger size="sm" className="w-full min-w-24">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map(([v, label]) => (
          <SelectItem key={v} value={String(v)}>
            {label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

/** One row of the formations table, laid out as the FIFA 14 Studio's formation screen (a game formation: read only):
 * whose it is, the drawing on the game's pitch, the teams that play it (with the basket's checkboxes) and per slot its
 * position, work rates and run arrows. The basket button sends it alone in the package. */
export function FormationPage() {
  const { t } = useI18n()
  const id = Number(useParams().id)
  const token = useToken()
  const { data, error } = useQuery({ queryKey: ['formation', token, id], queryFn: () => api.formation(id), enabled: !!token })
  usePageLabel(data?.name)
  const op = useBasketOp()
  const tree = useTreeOp()
  const [selected, setSelected] = useState<number | null>(null)
  if (error) return <p className="text-destructive">{error.message}</p>
  if (!data) return <LoadingBlock />
  const columns = data.columns
  const codes = Array.from({ length: SLOTS }, (_, i) => columns[`position${i}`])
  const roleOptions: [number, string][] = ROLES.map(([v, key]) => [v, t(key)])
  const arrows = (list: string[]): [number, string][] => list.map((a, v) => [v, v ? a : t('formations.runNone')])
  return (
    <div className="flex h-full min-h-[50rem] flex-col gap-4">
      <BackButton fallback={{ to: '/formations', label: t('nav.formations') }} />
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
          <h1 className="min-w-0 text-2xl font-semibold break-words">{data.name}</h1>
          <span className="shrink-0 text-sm text-muted-foreground tabular-nums">ID {data.id}</span>
          {data.shared && <Badge>{t('formations.shared')}</Badge>}
        </div>
        <BasketButton
          inside={data.in_basket}
          busy={op.isPending}
          onToggle={() => op.mutate({ op: data.in_basket ? 'remove_formation' : 'add_formation', args: { id } })}
        />
      </div>

      {/* on a wide screen the page fits the window: "Used by" takes the height left and scrolls itself */}
      <div className="grid gap-4 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-4 lg:min-h-0">
          <Section title={t('formations.ownerTitle')} className="shrink-0">
            {data.shared ? (
              <p className="text-sm text-muted-foreground">{t('formations.ownerShared')}</p>
            ) : (
              <p className="text-sm text-muted-foreground">
                {t('formations.ownerTeam')}{' '}
                {data.team_id !== null && (
                  <Link to={`/teams/${data.team_id}`} className="font-medium text-foreground underline-offset-4 hover:underline">
                    {data.team ?? `#${data.team_id}`}
                  </Link>
                )}
              </p>
            )}
          </Section>
          <Section title={t('formations.drawing')} description={t('formations.drawingGameHint')} className="shrink-0">
            <FormationPitch columns={columns} labels={data.position_names} selected={selected} onSelect={setSelected} />
            <p className="pt-2 text-xs text-muted-foreground">{t('formations.arrowsHint')}</p>
          </Section>
          <Section title={`${t('formations.usedBy')} (${data.teams.length})`} description={t('formations.usedByHint')} scroll className="max-h-[70vh] lg:h-0 lg:max-h-none lg:min-h-48 lg:flex-1">
            {data.teams.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-10">
                      <SelectAllHead rows={data.teams} total={data.teams.length} onPick={(ids, on) => tree.setMany(ids.map((i) => `team:${i}`), on ? 'all' : 'none')} />
                    </TableHead>
                    <TableHead className="w-full">{t('col.name')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.teams.map((tm) => (
                    <TableRow key={tm.id}>
                      <TableCell>
                        <RowSelect row={tm} />
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Crest id={tm.id} size={64} available={tm.has_crest} className="size-7 shrink-0" />
                          <Link to={`/teams/${tm.id}?tab=roster`} className="font-medium text-foreground underline-offset-4 hover:underline">
                            {tm.name}
                          </Link>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <p className="text-sm text-muted-foreground">{t('formations.notUsed')}</p>
            )}
          </Section>
        </div>
        <Section scroll title={t('formations.slots')} description={t('formations.slotsHint')} className="lg:max-h-full lg:self-start">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-8">#</TableHead>
                <TableHead>{t('formations.colPosition')}</TableHead>
                <TableHead>{t('formations.colAttackRole')}</TableHead>
                <TableHead>{t('formations.colDefenseRole')}</TableHead>
                <TableHead>{t('formations.colAttackRun')}</TableHead>
                <TableHead>{t('formations.colDefenseRun')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {codes.map((code, i) => (
                <TableRow key={i} className={cn(selected === i && 'bg-accent')} onClick={() => setSelected(i)}>
                  <TableCell className="tabular-nums text-muted-foreground">{i + 1}</TableCell>
                  <TableCell>{data.position_names[i] ?? String(code)}</TableCell>
                  {i === 0 ? (
                    // the game takes no work rate or run for the goalkeeper
                    <TableCell colSpan={4} className="text-muted-foreground">
                      —
                    </TableCell>
                  ) : (
                    <>
                      {(['attackingrole_', 'defensiverole_'] as const).map((c) => (
                        <TableCell key={c}>
                          <SmallSelect value={columns[`${c}${i}`] ?? 3} options={roleOptions} />
                        </TableCell>
                      ))}
                      <TableCell>
                        <SmallSelect value={columns[`attackingdirection_${i}`] ?? 0} options={arrows(ATTACK_ARROWS)} />
                      </TableCell>
                      <TableCell>
                        <SmallSelect value={columns[`defensivedirection_${i}`] ?? 0} options={arrows(DEFENSE_ARROWS)} />
                      </TableCell>
                    </>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      </div>
    </div>
  )
}
