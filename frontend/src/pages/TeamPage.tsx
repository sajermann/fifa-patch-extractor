import { useQuery } from '@tanstack/react-query'
import { CircleCheck, CircleX, CornerUpLeft, CornerUpRight, Crown, Eye, Goal, MoveUpRight, ScanFace, Target, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge as UiBadge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { api, chantAudioUrl } from '@/api/client'
import type { KitInfo, RGB, RosterRow, StadiumInfo, TeamDetail } from '@/api/types'
import { Badge, BasketCheck, ColorValue, Facts, FieldRows, FillScroll, OverallBadge, RawTable, Section, ValueBar } from '@/components/common/detail'
import { AdboardFiles, ColorDot, Crest, CrowdImage, EquipmentImage, KitImage, LeagueAdboards, LeagueImage, Photo } from '@/components/common/pictures'
import { LanguageNames } from '@/components/common/names'
import { FormationPitch } from '@/components/common/FormationPitch'
import { Preview3D } from '@/components/common/Preview3D'
import { Stadium3D, StadiumDetails } from '@/components/common/stadium'
import { DetailSelect, PartToggle, RowSelect, SelectAllHead, TreeBox, useTreeOp } from '@/components/common/selectionTree'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { hasMessage, useI18n, type MessageKey } from '@/i18n'
import { previewKit } from '@/lib/preview'
import { useTab } from '@/lib/tabs'
import { cn } from '@/lib/utils'
import { useBasketOp, useToken } from '@/state/queries'
import { BackButton, usePageLabel } from '@/lib/back'

const TABS = ['data', 'crest', 'kits', 'crowd', 'leagues', 'roster', 'stadium', 'other', 'raw'] as const
// the name columns in the FIFA 14 Studio's order
const NAME_COLUMNS = ['full', 'abbr15', 'abbr10', 'abbr7', 'abbr3', 'commentary']

/** Every name the game has for the item, labelled. */
export function NameList({ names, prefix }: { names: Record<string, string>; prefix: 'teamName' | 'leagueName' | 'nationName' | 'stadiumName' }) {
  const { t } = useI18n()
  return (
    <Facts
      items={Object.entries(names).map(([k, v]) => {
        const key = `${prefix}.${k}`
        return [hasMessage(key) ? t(key as MessageKey) : k, v]
      })}
    />
  )
}

/** The goalkeeper with the highest overall and the `n` best outfield players (no goalkeeper: the n + 1 best). */
function bestPlayers(roster: RosterRow[], n: number) {
  const byOverall = [...roster].sort((a, b) => (b.overall ?? 0) - (a.overall ?? 0) || a.id - b.id)
  const keeper = byOverall.find((p) => p.position_code === 0)
  if (!keeper) return byOverall.slice(0, n + 1).map((p) => p.id)
  return [keeper.id, ...byOverall.filter((p) => p.position_code !== 0).slice(0, n).map((p) => p.id)]
}

export function TeamPage() {
  const { t } = useI18n()
  const id = Number(useParams().id)
  const token = useToken()
  const { data, error } = useQuery({ queryKey: ['team', token, id], queryFn: () => api.team(id), enabled: !!token })
  usePageLabel(data?.name)
  const [tab, setTab] = useTab(TABS)
  if (error) return <p className="text-destructive">{error.message}</p>
  if (!data) return <LoadingBlock />
  const nobg = data.in_basket && data.crest_no_background
  const fill = tab === 'data'
  return (
    <div className={fill ? 'flex h-full min-h-[28rem] flex-col gap-4' : 'flex flex-col gap-4'}>
      <BackButton fallback={{ to: '/teams', label: t('nav.teams') }} />
      {/* one line like the FIFA 14 Studio's header: crest, name, leagues · ID */}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 flex-wrap items-center gap-3">
          <Crest id={id} size={256} available={data.has_crest} noBackground={nobg} className="size-24 shrink-0" />
          <h1 className="min-w-0 text-2xl font-semibold break-words">{data.name}</h1>
          <span className="shrink-0 text-sm text-muted-foreground tabular-nums">
            {data.national_team_of !== null && <>{t('teams.nationalTeam')} · </>}
            {data.leagues.map((l) => (
              <span key={l.id}>
                <Link to={`/leagues/${l.id}`} className="hover:underline">
                  {l.name}
                </Link>
                {' · '}
              </span>
            ))}
            ID {data.id}
          </span>
          {data.in_basket && <span className="shrink-0 text-sm">{t('teams.inBasketPlayers', { count: data.basket_players, total: data.player_count })}</span>}
        </div>
        <DetailSelect row={data} />
      </div>
      <Tabs value={tab} onValueChange={setTab} className={fill ? 'min-h-0 flex-1' : undefined}>
        <TabsList className="shrink-0">
          <TabsTrigger value="data">{t('tab.data')}</TabsTrigger>
          <TabsTrigger value="crest">{t('tab.crestColors')}</TabsTrigger>
          <TabsTrigger value="kits">{t('tab.kits', { count: data.kit_count })}</TabsTrigger>
          <TabsTrigger value="crowd">{t('tab.crowd')}</TabsTrigger>
          <TabsTrigger value="leagues">{t('section.leaguesCount', { count: data.league_rows.length })}</TabsTrigger>
          <TabsTrigger value="roster">{t('tab.roster', { count: data.roster.length })}</TabsTrigger>
          <TabsTrigger value="stadium">{t('tab.stadium')}</TabsTrigger>
          <TabsTrigger value="other">{t('tab.other')}</TabsTrigger>
          <TabsTrigger value="raw">{t('tab.raw')}</TabsTrigger>
        </TabsList>
        <TabsContent value="data" className="flex min-h-0 flex-col">
          <DataTab data={data} />
        </TabsContent>
        <TabsContent value="crest">
          <CrestTab data={data} />
        </TabsContent>
        <TabsContent value="kits">
          <Kits data={data} />
        </TabsContent>
        <TabsContent value="crowd">
          <CrowdTab data={data} />
        </TabsContent>
        <TabsContent value="leagues">
          <LeaguesTab data={data} />
        </TabsContent>
        <TabsContent value="roster">
          <Roster data={data} />
        </TabsContent>
        <TabsContent value="stadium">
          <Stadiums data={data} />
        </TabsContent>
        <TabsContent value="other">
          <OtherTab data={data} />
        </TabsContent>
        <TabsContent value="raw">
          <Section title={t('section.rawRow', { table: 'teams' })}>
            <RawTable raw={data.raw} />
          </Section>
        </TabsContent>
      </Tabs>
    </div>
  )
}

/** Same layout as the FIFA 14 Studio's Data tab (read-only): ratings and club in a column, the tactics beside them,
 * the names in every language below. */
function DataTab({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="grid min-h-24 items-start gap-4 overflow-auto lg:grid-cols-2">
        <div className="space-y-4">
          <Section title={t('team.ratings')}>
            <Facts
              items={[
                [t('col.overall'), <OverallBadge key="o" value={data.overall} />],
                [t('team.attack'), data.ratings.attack ?? '—'],
                [t('team.midfield'), data.ratings.midfield ?? '—'],
                [t('team.defense'), data.ratings.defense ?? '—'],
              ]}
            />
          </Section>
          <Section title={t('fieldGroup.club')}>
            <FieldRows
              rows={[
                ...['domesticprestige', 'internationalprestige'].map((k) => ({
                  label: label(t, k),
                  hint: hint(t, k),
                  value: <ValueBar value={data.club[k]} max={20} />,
                })),
                {
                  label: t('field.rivalteam'),
                  value: data.rival ? (
                    <Link to={`/teams/${data.rival.id}`} className="inline-flex items-center gap-1.5 hover:underline">
                      <Crest id={data.rival.id} size={32} className="size-4" />
                      {data.rival.name}
                    </Link>
                  ) : (
                    '—'
                  ),
                },
                { label: label(t, 'transferbudget'), value: data.club.transferbudget?.toLocaleString() ?? '—' },
              ]}
            />
          </Section>
        </div>
        {/* as the Studio: the three parts of the game's tactics menu, the positionings as their names */}
        <Section title={t('fieldGroup.tactics')}>
          <FieldRows
            rows={TACTICS.map((k) => ({
              heading: TACTIC_HEADINGS[k] && t(TACTIC_HEADINGS[k]),
              label: label(t, k),
              hint: hint(t, k),
              value: TACTIC_CHOICES.includes(k) ? choice(t, k, data.tactics[k]) : <ValueBar value={data.tactics[k]} min={1} max={100} />,
            }))}
          />
        </Section>
      </div>
      <Section scroll title={t('section.names')} className="min-h-36 flex-1">
        <LanguageNames columns={NAME_COLUMNS} prefix="teamName" names={data.language_names} />
      </Section>
    </div>
  )
}

/** The crest (as the game has it and without its background) and the team's colors, like the Studio's Crest and
 * colors tab. */
/** The team's crowd as the game has it: the 4 big flags (the crest on stripes of its colors) and the big banner of the
 * stands. A team without flags shows them checkered in the game; without a banner it shows the game's generic one. */
function CrowdTab({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const c = data.crowd
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <Section title={t('crowd.flags')} description={t('crowd.flagsHint')}>
        {c.flags > 0 ? (
          <div className="grid grid-cols-2 gap-4">
            {Array.from({ length: c.flags }, (_, i) => (
              <div key={i} className="space-y-2">
                <p className="text-sm font-medium">{t('crowd.flagN', { n: i + 1 })}</p>
                <CrowdImage team={data.id} part={`flag${i}`} size={256} className="aspect-square w-full rounded-lg border bg-muted/40 object-contain" />
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{t('crowd.noFlags')}</p>
        )}
        <div className="mt-4">
          <Facts items={[[t('crowd.readFrom'), c.flags_where ? `${c.flags_path} (${c.flags_where})` : '—']]} />
        </div>
      </Section>
      <Section title={t('crowd.banner')} description={t('crowd.bannerHint')}>
        {c.banner ? (
          <CrowdImage team={data.id} part="banner" size={1024} className="aspect-[2/1] w-full rounded border bg-muted/40 object-contain" />
        ) : (
          <p className="text-sm text-muted-foreground">{t('crowd.noBanner')}</p>
        )}
        <div className="mt-4">
          <Facts items={[[t('crowd.readFrom'), c.banner_where ? `${c.banner_path} (${c.banner_where})` : '—']]} />
        </div>
      </Section>
    </div>
  )
}

function CrestTab({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const op = useBasketOp()
  const checker = 'size-32 rounded bg-[repeating-conic-gradient(#8881_0_25%,transparent_0_50%)] bg-[length:16px_16px]'
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Section title={t('section.crest')}>
        <div className="flex flex-wrap items-center gap-6">
          <div className="text-center text-xs text-muted-foreground">
            <Crest id={data.id} size={256} available={data.has_crest} className={checker} />
            {t('teams.crestOriginal')}
          </div>
          {data.has_crest && (
            <div className="text-center text-xs text-muted-foreground">
              <Crest id={data.id} size={256} noBackground className={checker} />
              {t('teams.crestNoBackground')}
            </div>
          )}
        </div>
        {data.has_crest && (
          <div className="mt-4 flex items-center gap-3">
            <Switch
              id="nobg"
              checked={data.crest_no_background}
              disabled={!data.in_basket || op.isPending}
              onCheckedChange={(v) => op.mutate({ op: 'set_team', args: { id: data.id, crest_no_background: v } })}
            />
            <Label htmlFor="nobg" className="text-sm">
              {t('teams.crestNoBackgroundSwitch')}
            </Label>
          </div>
        )}
        {data.has_crest && !data.in_basket && <p className="mt-1 text-xs text-muted-foreground">{t('teams.crestSwitchHint')}</p>}
        <div className="mt-4">
          <Facts items={[[t('teams.crestFrom'), data.crest_where ?? '—']]} />
        </div>
      </Section>
      {/* as the Studio's colors: the label on top, the color in a square and its code in a box like an input */}
      <Section title={t('col.colors')}>
        <div className="space-y-4">
          {data.colors.map((c, i) => (
            <div key={i} className="space-y-1.5">
              <Label>{t('teams.colorN', { n: i + 1 })}</Label>
              <ColorValue rgb={c} />
            </div>
          ))}
        </div>
      </Section>
    </div>
  )
}

/** The leagues the team plays in (the Studio's Leagues tab, without the editing). */
function LeaguesTab({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const tree = useTreeOp()
  if (!data.league_rows.length) return <p className="py-6 text-sm text-muted-foreground">{t('teams.noLeagues')}</p>
  return (
    <Section title={t('section.leaguesCount', { count: data.league_rows.length })}>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <SelectAllHead rows={data.league_rows} total={data.league_rows.length} onPick={(ids, on) => tree.setMany(ids.map((i) => `league:${i}`), on ? 'all' : 'none')} />
            </TableHead>
            <TableHead className="w-12 min-w-12" />
            <TableHead className="w-full">{t('col.name')}</TableHead>
            <TableHead className="text-right">{t('col.country')}</TableHead>
            <TableHead className="w-28 text-center">{t('col.level')}</TableHead>
            <TableHead className="w-28 text-center">{t('col.teams')}</TableHead>
            <TableHead className="w-28 text-center">{t('col.adboards')}</TableHead>
            <TableHead className="w-28">{t('col.id')}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.league_rows.map((l) => (
            <TableRow key={l.id}>
              <TableCell>
                <RowSelect row={l} />
              </TableCell>
              <TableCell>
                <LeagueImage id={l.id} size={64} available={l.has_logo} className="size-8 shrink-0" />
              </TableCell>
              <TableCell>
                <Link to={`/leagues/${l.id}`} className="font-medium text-foreground underline-offset-4 hover:underline">
                  {l.name}
                </Link>
              </TableCell>
              <TableCell className="text-right">
                {l.country_id !== null && l.country ? (
                  <Link to={`/nations/${l.country_id}`} className="font-medium text-foreground underline-offset-4 hover:underline focus-visible:underline">
                    {l.country}
                  </Link>
                ) : l.country ?? '—'}
              </TableCell>
              <TableCell className="text-center tabular-nums">{l.level ?? '—'}</TableCell>
              <TableCell className="text-center tabular-nums">{l.team_count}</TableCell>
              <TableCell><LeagueAdboards names={l.adboard_names} boardLink={(name) => `/adboards/${encodeURIComponent(name)}`} /></TableCell>
              <TableCell className="text-muted-foreground tabular-nums">{l.id}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Section>
  )
}

/** A database column's label (field.<column>, as in the FIFA 14 Studio), else the column itself. */
const label = (t: (k: MessageKey) => string, column: string) => (hasMessage(`field.${column}`) ? t(`field.${column}` as MessageKey) : column)
const hint = (t: (k: MessageKey) => string, column: string) => (hasMessage(`field.${column}.hint`) ? t(`field.${column}.hint` as MessageKey) : undefined)
/** The name of a choice of a tactic (option.<column>.<value>), or the number when it has none. */
const choice = (t: (k: MessageKey) => string, column: string, value: number | null | undefined) =>
  value === null || value === undefined ? '—' : hasMessage(`option.${column}.${value}`) ? t(`option.${column}.${value}` as MessageKey) : value

/** The tactics in the order of the game's menu (as the Studio), its three parts and the two-choice fields. */
const TACTICS = ['busbuildupspeed', 'buspassing', 'busdribbling', 'buspositioning', 'ccpassing', 'cccrossing', 'ccshooting', 'ccpositioning', 'defmentality', 'defaggression', 'defteamwidth', 'defdefenderline']
const TACTIC_HEADINGS: Record<string, MessageKey> = { busbuildupspeed: 'tactics.buildUp', ccpassing: 'tactics.chanceCreation', defmentality: 'tactics.defence' }
const TACTIC_CHOICES = ['buspositioning', 'ccpositioning', 'defdefenderline']

function Roster({ data }: { data: TeamDetail }) {
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
      <div className="min-w-0 space-y-4">
        <RosterTable data={data} />
        <Takers data={data} />
      </div>
      <Formation data={data} />
    </div>
  )
}

// captain and set-piece takers, as the FIFA 14 Studio shows them (a column of the squad table and a card below it)
const ROLES: { key: 'captain' | keyof TeamDetail['takers']; label: MessageKey; icon: LucideIcon }[] = [
  { key: 'captain', label: 'takers.captainRole', icon: Crown },
  { key: 'penalty', label: 'takers.penalty', icon: Target },
  { key: 'free_kick', label: 'takers.freeKick', icon: Goal },
  { key: 'long_free_kick', label: 'takers.longFreeKick', icon: MoveUpRight },
  { key: 'left_corner', label: 'takers.leftCorner', icon: CornerUpLeft },
  { key: 'right_corner', label: 'takers.rightCorner', icon: CornerUpRight },
]
const roleOf = (data: TeamDetail, key: (typeof ROLES)[number]['key']) => (key === 'captain' ? data.captain : data.takers[key])

/** Who is the captain and who takes each set piece (read-only). */
function Takers({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  return (
    <Section title={t('takers.title')}>
      <div className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
        {ROLES.map(({ key, label, icon: Icon }) => {
          const who = roleOf(data, key)
          return (
            <div key={key} className="grid gap-1 text-sm">
              <span className="flex items-center gap-1.5 font-medium">
                <Icon className="size-4" /> {t(label)}
              </span>
              {who ? (
                <Link to={`/players/${who.id}`} className="hover:underline">
                  {who.name}
                </Link>
              ) : (
                <span className="text-muted-foreground">—</span>
              )}
            </div>
          )
        })}
      </div>
    </Section>
  )
}

/** The name as it fits under a dot of the pitch (as the Studio). */
const shortName = (name: string) => {
  if (name.length <= 14) return name
  const last = name.split(' ').pop() ?? name
  return last.length <= 14 ? last : `${name.slice(0, 13)}…`
}

/** The team's formation on the Studio's pitch, upright: each of the 11 places at the x/y of the team's formations row,
 * the starter there (the squad player whose position is that code) with his number, the place's position under it and
 * his name under that; the dot takes the color of the player's own position. */
function Formation({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const f = data.formation
  const used = new Set<number>()
  const starters = (f?.positions ?? []).map((p) => {
    const found = data.roster.find((r) => r.link_position === p.code && !used.has(r.id))
    if (found) used.add(found.id)
    return found
  })
  const columns: Record<string, number> = {}
  f?.positions.forEach((p, i) => {
    columns[`offset${i}x`] = p.x ?? 0.5
    columns[`offset${i}y`] = p.y ?? 0.5
    if (p.code !== null) columns[`position${i}`] = p.code
  })
  return (
    <Section
      title={
        f?.name ? (
          <>
            {t('squad.formation')}:{' '}
            {f.id !== null ? (
              <Link to={`/formations/${f.id}`} className="underline-offset-4 hover:underline">
                {f.name}
              </Link>
            ) : (
              f.name
            )}
          </>
        ) : (
          t('squad.formation')
        )
      }
      className="xl:sticky xl:top-0"
    >
      {f ? (
        <>
          <FormationPitch
            columns={columns}
            vertical
            arrows={false}
            captions={f.positions.map((p) => p.name ?? (p.code !== null ? String(p.code) : ''))}
            inner={starters.map((r) => (r?.jersey_number != null ? String(r.jersey_number) : null))}
            labels={starters.map((r) => (r ? shortName(r.name) : '—'))}
            dim={starters.map((r) => !r)}
            colors={starters.map((r) => r?.position_code)}
          />
          <p className="mt-2 text-xs text-muted-foreground">{t('teams.formationHint')}</p>
        </>
      ) : (
        <p className="text-sm text-muted-foreground">{t('teams.noFormation')}</p>
      )}
    </Section>
  )
}

const SCROLL_RESERVE = 250 // height kept under the table for the captain and takers card (as the FIFA 14 Studio)

function RosterTable({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const op = useBasketOp()
  const [n, setN] = useState(12)
  const setPlayers = (players: number[]) => op.mutate({ op: 'set_team', args: { id: data.id, players } })
  const picked = data.roster.filter((p) => p.picked).map((p) => p.id)
  const toggle = (pid: number, on: boolean) => setPlayers(on ? [...picked, pid] : picked.filter((x) => x !== pid))
  return (
    <Section
      title={data.in_basket ? t('teams.rosterPicked', { count: picked.length, total: data.roster.length }) : t('teams.rosterNotInBasket')}
      action={
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" disabled={op.isPending} onClick={() => setPlayers(data.roster.map((p) => p.id))}>
            {t('teams.pickAll')}
          </Button>
          <Button size="sm" variant="outline" disabled={op.isPending || !data.in_basket} onClick={() => setPlayers([])}>
            {t('teams.pickNone')}
          </Button>
          <div className="flex items-center gap-1">
            <Button size="sm" variant="outline" disabled={op.isPending} onClick={() => setPlayers(bestPlayers(data.roster, n))}>
              {t('teams.pickBest', { count: n })}
            </Button>
            <Input type="number" min={1} max={40} value={n} onChange={(e) => setN(Math.max(1, Math.min(40, Number(e.target.value) || 1)))} className="h-8 w-16" aria-label={t('teams.bestCount')} />
          </div>
        </div>
      }
    >
      {/* the players scroll inside the card, with the header on top (like the FIFA 14 Studio's squad) */}
      <FillScroll reserve={SCROLL_RESERVE}>
      <Table>
        <TableHeader className="sticky top-0 z-10 shadow-[0_1px_0_var(--border)] [&_th]:bg-card">
          <TableRow>
            <TableHead className="w-10">
              <TreeBox
                state={picked.length === 0 ? 'none' : picked.length === data.roster.length ? 'full' : 'part'}
                disabled={op.isPending || !data.roster.length}
                label={t('selectAll.label')}
                onClick={() => setPlayers(picked.length === data.roster.length ? [] : data.roster.map((p) => p.id))}
              />
            </TableHead>
            <TableHead className="w-10" />
            <TableHead>{t('col.name')}</TableHead>
            <TableHead className="w-20 text-center">{t('col.overall')}</TableHead>
            <TableHead className="w-20 text-center">{t('col.number')}</TableHead>
            <TableHead className="w-28 text-center">{t('col.position')}</TableHead>
            {ROLES.map(({ key, label, icon: Icon }) => (
              <TableHead key={key} className="w-8 px-1 text-center" title={t(label)}>
                <Icon className="mx-auto size-4" aria-label={t(label)} />
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {data.roster.map((p) => (
            <TableRow key={p.id}>
              <TableCell>
                <BasketCheck checked={p.picked} disabled={op.isPending} label={t('teams.pickPlayer')} onChange={(v) => toggle(p.id, v)} />
              </TableCell>
              <TableCell>
                <Photo id={p.id} size={64} available={p.has_photo} className="size-8 rounded" />
              </TableCell>
              <TableCell>
                <span className="inline-flex items-center gap-2">
                  <Link to={`/players/${p.id}`} className="font-medium text-foreground underline-offset-4 hover:underline">
                    {p.name}
                  </Link>
                  {p.has_face && <ScanFace className="size-4 text-emerald-600 dark:text-emerald-400" />}
                </span>
              </TableCell>
              <TableCell className="text-center">
                <OverallBadge value={p.overall} />
              </TableCell>
              <TableCell className="text-center tabular-nums">{p.jersey_number ?? '—'}</TableCell>
              <TableCell className="text-center">
                <Badge>{p.link_position_name ?? p.link_position ?? '—'}</Badge>
              </TableCell>
              {ROLES.map(({ key, label, icon: Icon }) => (
                <TableCell key={key} className="px-1 text-center">
                  {roleOf(data, key)?.id === p.id && <Icon className="mx-auto size-4 text-primary" aria-label={t(label)} />}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      </FillScroll>
    </Section>
  )
}

/** A yes/no value of a kit (a placement code: 0 = no). */
function YesNo({ on }: { on: boolean }) {
  const { t } = useI18n()
  return on ? (
    <CircleCheck className="size-4 text-emerald-600 dark:text-emerald-400" aria-label={t('common.yes')} />
  ) : (
    <CircleX className="size-4 text-destructive" aria-label={t('common.no')} />
  )
}

/** Digits the game does not find in a number file: it shows the kit without them (so does the preview). */
function MissingDigits({ label, digits }: { label: string; digits: number[] }) {
  const { t } = useI18n()
  if (!digits.length) return null
  return (
    <p className="text-xs text-destructive">
      {label}: {digits.length === 10 ? t('kit.missingAll') : t('kit.missingSome', { digits: digits.join(', ') })}
    </p>
  )
}

/** The kit's name and number values with their meaning (as the FIFA 14 Studio names them), in two columns. */
function KitFacts({ kit: k }: { kit: KitInfo }) {
  const { t } = useI18n()
  const f = k.fields
  const num = (v: number | null | undefined) => (v === null || v === undefined ? '—' : v)
  const color = (rgb: RGB | null, code: number | null | undefined) =>
    code === null || code === undefined ? (
      '—'
    ) : (
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
        {t('kit.colorN', { n: code })}
        {rgb && <ColorDot rgb={rgb} />}
      </span>
    )
  const layout = f.jerseynamelayouttype
  const items: [string, React.ReactNode][] = [
    [t('kit.nameColor'), k.name_color ? <ColorDot key="n" rgb={k.name_color} /> : '—'],
    [t('kit.collar'), f.jerseycollargeometrytype === undefined || f.jerseycollargeometrytype === null ? '—' : t('kit.collarOption', { n: f.jerseycollargeometrytype })],
    [t('kit.showName'), <YesNo key="s" on={!!f.jerseybacknameplacementcode} />],
    [t('kit.nameLayout'), layout === 0 ? t('kit.nameStraight') : layout === 1 ? t('kit.nameArc') : num(layout)],
    [t('kit.nameCase'), num(f.jerseybacknamefontcase)],
    [t('kit.frontNumber'), <YesNo key="fn" on={!!f.jerseyfrontnumberplacementcode} />],
    [t('kit.numberFont'), num(f.numberfonttype)],
    [t('kit.numberColor'), color(k.number_rgb, f.numbercolor)],
    [t('kit.shortsNumberOn'), <YesNo key="sn" on={!!f.shortsnumberplacementcode} />],
    [t('kit.shortsNumberFont'), num(f.shortsnumberfonttype)],
    [t('kit.shortsNumberColor'), color(k.shorts_number_rgb, f.shortsnumbercolor)],
  ]
  return (
    <div className="space-y-2">
      <dl className="grid gap-x-8 gap-y-1.5 text-sm sm:grid-cols-2">
        {items.map(([label, value]) => (
          <div key={label} className="flex items-center justify-between gap-3">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="min-w-0 text-right break-words">{value}</dd>
          </div>
        ))}
      </dl>
      <MissingDigits label={t('kit.numberFont')} digits={k.number_missing} />
      {!!f.shortsnumberplacementcode && <MissingDigits label={t('kit.shortsNumberFont')} digits={k.shorts_number_missing} />}
    </div>
  )
}

function kitTitle(t: (k: MessageKey, p?: Record<string, unknown>) => string, kit: KitInfo) {
  return kit.role ? t(`kitRole.${kit.role}` as MessageKey) : t('kitRole.other', { type: kit.type })
}

/** The player whose face, name and number the preview shows: a goalkeeper for the goalkeeper kit, else the first
 * outfield player of the squad (as the FIFA 14 Studio does). */
function wearerOf(roster: RosterRow[], kind: number) {
  const isKeeper = (r: RosterRow) => (r.link_position ?? r.position_code) === 0
  const row = (kind === 2 ? roster.find(isKeeper) : roster.find((r) => !isKeeper(r))) ?? roster[0]
  return { id: row?.id ?? 0, number: row?.jersey_number ?? (kind === 2 ? 1 : 10), name: row?.back_name || row?.name || null }
}

function Kits({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const token = useToken()
  const [shown, setShown] = useState<number | null>(null)
  const { data: kits, error } = useQuery({ queryKey: ['team-kits', token, data.id], queryFn: () => api.teamKits(data.id), enabled: !!token, staleTime: Infinity })
  if (error) return <p className="text-destructive">{error.message}</p>
  if (!kits) return <LoadingBlock />
  if (!kits.length) return <p className="py-6 text-sm text-muted-foreground">{t('teams.noKits')}</p>
  const kit = kits.find((k) => k.type === shown) ?? kits[0]
  const wearer = wearerOf(data.roster, kit.type)
  const preview = previewKit(token, data.id, kit.type, { collar: kit.fields.jerseycollargeometrytype ?? 0, number: wearer.number, name: wearer.name })
  return (
    <Section
      title={t('kit.title')}
      description={t('kit.hint')}
      action={<PartToggle nodeKey={`fonts:${data.id}`} state={data.basket_parts.fonts ?? null} label={t('kitFonts.inPackage')} hint={t('kitFonts.inPackageHint')} />}
    >
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="grid gap-4 2xl:grid-cols-2">
          {kits.map((k) => (
            // the kit being previewed gets a ring, like in the FIFA 14 Studio
            <div key={k.type} className={cn('space-y-4 rounded-lg border p-4', k.type === kit.type && 'ring-2 ring-primary/50')}>
              <div className="flex items-center justify-between gap-2">
                <p className="font-medium">{kitTitle(t, k)}</p>
                <div className="flex items-center gap-2">
                  <Badge>{k.where ?? '—'}</Badge>
                  <Button size="sm" variant={k.type === kit.type ? 'secondary' : 'ghost'} onClick={() => setShown(k.type)} title={t('kit.previewHint')}>
                    <Eye /> {t('kit.preview')}
                  </Button>
                </div>
              </div>
              <div className="flex flex-wrap gap-4">
                <KitImage team={data.id} type={k.type} part="jersey" size={512} className="size-56 rounded border bg-muted/40" />
                <KitImage team={data.id} type={k.type} part="shorts" size={512} className="h-56 w-56 rounded border bg-muted/40" />
              </div>
              <div className="space-y-3">
                <KitFacts kit={k} />
                {/* the long values, one per line */}
                <Facts
                  items={[
                    [t('kit.nameFont'), k.fields.jerseynamefonttype === undefined || k.fields.jerseynamefonttype === null ? '—' : k.name_font_name ? `${k.name_font_name} (${k.fields.jerseynamefonttype})` : k.fields.jerseynamefonttype],
                    [t('kit.file'), <span key="f" className="font-mono text-xs break-all">{k.source_path}</span>],
                  ]}
                />
              </div>
            </div>
          ))}
        </div>
        <div className="space-y-2 rounded-lg border bg-card p-3 lg:sticky lg:top-0">
          <div>
            <p className="font-medium">{t('preview.kitTitle', { kit: kitTitle(t, kit) })}</p>
            <p className="text-xs text-muted-foreground">{t('preview.kitHint')}</p>
          </div>
          <Preview3D kit={preview} wearer={wearer.id} />
        </div>
      </div>
    </Section>
  )
}

/** The team's stadium, as the FIFA 14 Studio's tab (without its buttons): data and pictures in one box (a click opens a
 * picture big), the 3D preview below, always on. Files and database row: the stadium's own page. */
function TeamStadium({ stadium, customName }: { stadium: StadiumInfo; customName: string | null }) {
  return (
    <div className="space-y-4">
      <StadiumDetails stadium={stadium} customName={customName} grid linkToStadium />
      <Stadium3D stadium={stadium} open className="h-[70vh]" />
    </div>
  )
}

function Stadiums({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  if (!data.stadiums.length) return <p className="py-6 text-sm text-muted-foreground">{t('teams.noStadium')}</p>
  return (
    <div className="space-y-4">
      <div className="rounded-lg border bg-card p-3">
        <PartToggle nodeKey={`stadium:${data.id}`} state={data.basket_parts.stadium} label={t('stadium.inPackage')} hint={t('stadium.inPackageHint')} />
      </div>
      {data.stadiums.map((s) => (
        <TeamStadium key={s.id} stadium={s} customName={data.stadiums.length === 1 ? data.stadium_custom_name : null} />
      ))}
    </div>
  )
}

function OtherTab({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const ball = data.ball
  const ballName = ball && (ball.name ?? t('equipment.unnamed', { code: ball.code }))
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <Section
        title={t('adboard.title')}
        description={t('adboard.teamFiles')}
        action={<PartToggle nodeKey={`adboards:${data.id}`} state={data.basket_parts.adboards} label={t('part.inPackage')} />}
      >
        {data.adboards.length ? <AdboardFiles names={data.adboards} /> : <p className="text-sm text-muted-foreground">{t('adboard.none')}</p>}
      </Section>
      <Section
        title={t('teamBall.title')}
        description={t('teamBall.description')}
        action={<PartToggle nodeKey={`ball:${data.id}`} state={data.basket_parts.ball} label={t('part.inPackage')} />}
      >
        {ball ? (
          <div className="flex items-center gap-3 rounded-lg border p-3">
            <EquipmentImage kind="balls" code={ball.code} size={128} className="size-12 object-contain" />
            <div className="min-w-0">
              {ball.found === false ? (
                <span className="block truncate font-medium">{ballName}</span>
              ) : (
                <Link to={`/balls/${ball.code}`} state={{ origin: data.name }} className="block truncate font-medium underline-offset-2 hover:underline">
                  {ballName}
                </Link>
              )}
              <span className="text-xs text-muted-foreground">{t('equipment.codeLabel', { code: ball.code })}</span>
            </div>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{t('teamBall.none')}</p>
        )}
      </Section>
      <TeamChants data={data} />
    </div>
  )
}

function TeamChants({ data }: { data: TeamDetail }) {
  const { t } = useI18n()
  const token = useToken()
  const selected = data.chants.filter((chant) => chant.state === 'full').length
  const state = selected === 0 ? 'none' : selected === data.chants.length ? 'full' : 'part'
  return (
    <Section
      title={t('chants.title')}
      className="lg:col-span-2"
      action={data.chants.length > 0 && (
        <PartToggle nodeKey={`chants:${data.id}`} state={state} label={t('chants.selectAll')} />
      )}
    >
      {data.chants.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t('chants.none')}</p>
      ) : (
        <>
          {!data.chant_preview && <p className="mb-3 text-sm text-muted-foreground">{t('chants.noDecoder')}</p>}
          <ul className="divide-y rounded-lg border">
            {data.chants.map((chant) => {
              const name = chant.name ?? t('chants.unnamed', { code: chant.sample_id })
              return (
                <li key={chant.id} className="grid items-center gap-x-4 gap-y-2 p-3 sm:grid-cols-[minmax(0,1fr)_minmax(12rem,20rem)_auto]">
                  <div className="min-w-0">
                    <p className="break-words text-sm font-medium">{name}</p>
                  </div>
                  <div>
                    {data.chant_preview && <ChantPlayer key={token} src={chantAudioUrl(data.id, chant.id, token)} name={name} />}
                  </div>
                  <PartToggle nodeKey={`chant:${data.id}:${chant.id}`} state={chant.state} label={t('part.inPackage')} />
                  {chant.groups.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 sm:col-span-3">
                      {chant.groups.map((group) => {
                        const key = `chants.group.${group}`
                        return (
                          <UiBadge key={group} className="h-6 px-2.5">
                            {hasMessage(key) ? t(key as MessageKey) : group}
                          </UiBadge>
                        )
                      })}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
    </Section>
  )
}

function ChantPlayer({ src, name }: { src: string; name: string }) {
  const { t } = useI18n()
  const [failed, setFailed] = useState(false)
  return (
    <>
      <audio controls preload="none" src={src} aria-label={t('chants.play', { name })}
        onError={() => setFailed(true)} onCanPlay={() => setFailed(false)} className="h-9 w-full" />
      {failed && <p role="status" className="mt-1 text-xs text-destructive">{t('chants.playFailed')}</p>}
    </>
  )
}
