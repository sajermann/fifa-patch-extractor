import { useQuery } from '@tanstack/react-query'
import { Landmark } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { api } from '@/api/client'
import { BasketButton, Section } from '@/components/common/detail'
import { Crest, DressingImage, StadiumImage } from '@/components/common/pictures'
import { LanguageNames } from '@/components/common/names'
import { RowSelect, SelectAllHead, useTreeOp } from '@/components/common/selectionTree'
import { Stadium3D, StadiumDatabase, StadiumDetails, StadiumFields } from '@/components/common/stadium'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { StadiumSideline } from '@/components/common/sideline'
import { useI18n } from '@/i18n'
import { BackButton, usePageLabel } from '@/lib/back'
import { useTab } from '@/lib/tabs'
import { useBasketOp, useToken } from '@/state/queries'

const TABS = ['overview', 'data', 'sideline', 'raw'] as const

/** One stadium. The Overview tab is laid out as the FIFA 14 Studio's: the data and pictures on top; below, the
 * dressing over the teams that play there on the left and the 3D (always open) on the right. */
export function StadiumPage() {
  const { t } = useI18n()
  const id = Number(useParams().id)
  const token = useToken()
  const { data, error } = useQuery({ queryKey: ['stadium', token, id], queryFn: () => api.stadium(id), enabled: !!token })
  usePageLabel(data?.name)
  const op = useBasketOp()
  const tree = useTreeOp()
  const [tab, setTab] = useTab(TABS)
  if (error) return <p className="text-destructive">{error.message}</p>
  if (!data) return <LoadingBlock />
  return (
    <div className="flex h-full min-h-[32rem] flex-col gap-4">
      <BackButton fallback={{ to: '/stadiums', label: t('nav.stadiums') }} />
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        {/* the picture, then the name with its country and ID on one line (as the FIFA 14 Studio) */}
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          {data.detail.pictures.length ? (
            <StadiumImage id={data.id} variant={data.detail.pictures[0]} size={256} className="h-24 w-[150px] shrink-0 rounded-lg object-cover" />
          ) : (
            <span className="inline-flex h-24 w-[150px] shrink-0 items-center justify-center rounded-lg bg-muted/40 text-muted-foreground/50">
              <Landmark className="size-6" />
            </span>
          )}
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            <h1 className="min-w-0 text-2xl font-semibold break-words">{data.name}</h1>
            <span className="shrink-0 text-sm text-muted-foreground tabular-nums">
              {data.detail.country_id !== null && data.detail.country && (
                <>
                  <Link to={`/nations/${data.detail.country_id}`} className="hover:underline">
                    {data.detail.country}
                  </Link>
                  {' · '}
                </>
              )}
              ID {data.id}
            </span>
          </div>
        </div>
        <BasketButton
          inside={data.in_basket}
          busy={op.isPending}
          onToggle={() => op.mutate({ op: data.in_basket ? 'remove_stadium' : 'add_stadium', args: { id } })}
        />
      </div>
      <Tabs value={tab} onValueChange={setTab} className="flex min-h-0 flex-1 flex-col">
        <TabsList>
          <TabsTrigger value="overview">{t('tab.overview')}</TabsTrigger>
          <TabsTrigger value="data">{t('tab.data')}</TabsTrigger>
          <TabsTrigger value="sideline">{t('sideline.tab')}</TabsTrigger>
          <TabsTrigger value="raw">{t('tab.raw')}</TabsTrigger>
        </TabsList>
        {/* as the FIFA 14 Studio: the data and pictures on top; below, the dressing over the teams and the 3D on the right */}
        <TabsContent value="overview" className="min-h-0 flex-1 space-y-4 overflow-auto">
          <StadiumDetails stadium={data.detail} title={t('section.details')} grid />
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="flex min-w-0 flex-col gap-4">
              <Section title={t('stadium.dressing')}>
                <p className="mb-3 text-xs text-muted-foreground">{t('stadium.dressingHint')}</p>
                {data.dressings.length === 0 ? (
                  <p className="text-sm text-muted-foreground">{t('stadium.dressingNone')}</p>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {data.dressings.map((d) => (
                      <figure key={d.name} className="min-w-0 space-y-1">
                        <DressingImage sid={data.id} name={d.name} size={1024} className="aspect-[2/1] w-full rounded border bg-muted/40" />
                        <figcaption className="text-xs text-muted-foreground">
                          {d.tournament === null ? t('stadium.dressingAny') : (d.league ?? t('stadium.dressingTournament', { id: d.tournament }))}
                        </figcaption>
                      </figure>
                    ))}
                  </div>
                )}
              </Section>
              <Section scroll className="max-h-[70vh] lg:h-0 lg:max-h-none lg:min-h-64 lg:flex-1" title={t('stadiums.teams', { count: data.teams.length })}>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-10">
                        <SelectAllHead rows={data.teams} total={data.teams.length} onPick={(ids, on) => tree.setMany(ids.map((i) => `team:${i}`), on ? 'all' : 'none')} />
                      </TableHead>
                      <TableHead className="w-full">{t('col.name')}</TableHead>
                      <TableHead className="text-right">{t('col.customName')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.teams.length === 0 && (
                      <TableRow>
                        <TableCell colSpan={3} className="py-8 text-center text-muted-foreground">
                          {t('stadiums.noTeams')}
                        </TableCell>
                      </TableRow>
                    )}
                    {data.teams.map((tm) => (
                      <TableRow key={tm.id}>
                        <TableCell>
                          <RowSelect row={tm} />
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-2">
                            <Crest id={tm.id} size={64} available={tm.has_crest} className="size-7 shrink-0" />
                            <Link to={`/teams/${tm.id}?tab=stadium`} className="font-medium text-foreground underline-offset-4 hover:underline">
                              {tm.name}
                            </Link>
                          </div>
                        </TableCell>
                        <TableCell className="text-right">{tm.stadium_custom_name ?? '—'}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Section>
            </div>
            {/* the 3D follows the height of the left column (at least 70% of the screen), never the other way */}
            <div className="relative lg:min-h-[70vh]">
              <Stadium3D stadium={data.detail} open className="h-[70vh] lg:absolute lg:inset-0 lg:h-auto" />
            </div>
          </div>
        </TabsContent>
        <TabsContent value="data" className="min-h-0 flex-1 space-y-4 overflow-auto">
          <Section title={t('section.names')}>
            <LanguageNames columns={data.name_keys} prefix="stadiumName" names={data.language_names} />
          </Section>
          <StadiumFields stadium={data.detail} />
        </TabsContent>
        <TabsContent value="sideline" className="min-h-0 flex-1 space-y-4 overflow-auto">
          <StadiumSideline stadium={data.detail} />
        </TabsContent>
        <TabsContent value="raw" className="min-h-0 flex-1 overflow-auto">
          <StadiumDatabase stadium={data.detail} />
        </TabsContent>
      </Tabs>
    </div>
  )
}
