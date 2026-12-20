import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { api } from '@/api/client'
import type { AdboardDetail } from '@/api/types'
import { Badge, Facts, Section } from '@/components/common/detail'
import { AdboardImage } from '@/components/common/pictures'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { useI18n } from '@/i18n'
import { BackButton, usePageLabel } from '@/lib/back'
import { useToken } from '@/state/queries'

const BANDS = 16
const LINK = 'underline-offset-4 hover:underline focus-visible:underline'

function BoardUsage({ board }: { board: AdboardDetail }) {
  const { t } = useI18n()
  if (board.kind === 'game') {
    return (
      <Section scroll className="flex-1" title={t('adboards.usedBy')} description={t('adboards.gameUsage')}>
        {board.competitions.length || board.default ? (
          <ul className="space-y-1 text-sm">
            {board.competitions.map(({ id, name }) => (
              <li key={id}>
                {name ? <Link to={`/leagues/${id}?tab=adboards`} className={LINK}>{name}</Link> : t('adboards.competitionId', { id })}
              </li>
            ))}
            {board.default && <li>{t('adboards.defaultUsage')}</li>}
          </ul>
        ) : <p className="text-sm text-muted-foreground">{t('adboards.noKnownCompetition')}</p>}
      </Section>
    )
  }

  const scope = (id: number | null, name: string | null, path: string) =>
    name ? <Link to={path} className={LINK}>{name} ({id})</Link> : (id ?? t('adboards.any'))

  return (
    <Section scroll className="flex-1" title={t('adboards.usedBy')} description={t('adboards.patchUsage')}>
      <Facts items={[
        [t('col.team'), scope(board.team_id, board.team, `/teams/${board.team_id}?tab=other`)],
        [t('col.league'), scope(board.tournament, board.league, `/leagues/${board.tournament}?tab=adboards`)],
        [t('adboards.stadiumLabel'), scope(board.stadium, board.stadium_name, `/stadiums/${board.stadium}`)],
        [t('adboards.variantLabel'), board.variant],
      ]} />
    </Section>
  )
}

export function AdboardPage() {
  const { t } = useI18n()
  const { name = '' } = useParams()
  const token = useToken()
  const { data, error } = useQuery({ queryKey: ['adboard', token, name], queryFn: () => api.adboard(name), enabled: !!token })
  usePageLabel(data?.id)

  return (
    <div className="flex flex-col gap-4 lg:h-full lg:min-h-[32rem]">
      <BackButton fallback={{ to: '/adboards', label: t('nav.adboards') }} />
      {error ? <p className="text-sm text-destructive">{error.message}</p> : !data ? <LoadingBlock /> : (
        <>
          <div className="flex shrink-0 flex-wrap items-center gap-3">
            <AdboardImage name={data.id} size={96} alt={data.id} className="aspect-[1/2] w-12 rounded border object-fill" />
            <h1 className="min-w-0 text-2xl font-semibold wrap-anywhere">{data.id}</h1>
            <Badge>{t(data.kind === 'game' ? 'adboards.kindGame' : 'adboards.kindSpecific')}</Badge>
          </div>
          <div className="grid min-w-0 gap-4 lg:min-h-0 lg:flex-1 lg:grid-cols-2">
            <div className="flex min-h-0 min-w-0 flex-col gap-4">
              <Section className="shrink-0" title={t('col.name')}>
                <p className="text-sm wrap-anywhere">{data.id}</p>
              </Section>
              <BoardUsage board={data} />
            </div>
            <Section scroll title={t('adboards.picture')} description={t('adboards.pictureHint', { bands: BANDS })}>
              <div className="flex w-full items-center justify-center lg:@container-size lg:h-full lg:min-h-40">
                <div className="grid w-full max-w-[17.75rem] grid-cols-[1.5rem_minmax(0,1fr)] gap-1 lg:max-w-[calc(50cqh+1.75rem)]">
                  <div className="flex flex-col" aria-hidden="true">
                    {Array.from({ length: BANDS }, (_, i) => (
                      <span key={i} className="flex flex-1 items-center justify-end pr-1 text-[10px] text-muted-foreground tabular-nums">
                        {i + 1}
                      </span>
                    ))}
                  </div>
                  <AdboardImage name={data.id} alt={data.id} className="aspect-[1/2] w-full rounded border object-fill" />
                </div>
              </div>
            </Section>
          </div>
        </>
      )}
    </div>
  )
}
