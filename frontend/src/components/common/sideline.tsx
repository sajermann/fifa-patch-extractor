import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { api } from '@/api/client'
import type { StadiumInfo } from '@/api/types'
import { Facts, Section } from '@/components/common/detail'
import { Stadium3D } from '@/components/common/stadium'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'
import { useToken } from '@/state/queries'
import { areaOf, benchOf, SidelineDrawing, TEAMS } from './sidelineDrawing'

/** The tab of the coaches and the substitutes, laid out as the FIFA 14 Studio's: what the stadium has, or nothing. */
export function StadiumSideline({ stadium }: { stadium: StadiumInfo }) {
  const { id } = stadium
  const { t, lang } = useI18n()
  const token = useToken()
  const { data, error } = useQuery({ queryKey: ['stadium-sideline', token, id], queryFn: () => api.stadiumSideline(id), enabled: !!token })
  if (error) return <p className="text-sm text-destructive">{error.message}</p>
  if (!data) return <LoadingBlock />
  const meters = (v: number, digits: number) => `${v.toLocaleString(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits })} m`
  const place = (v: number, digits: number) => (v === 0 ? meters(0, digits) : `${meters(Math.abs(v), digits)} ${t(v < 0 ? 'sideline.left' : 'sideline.right')}`)
  const range = (from: string, to: string) => t('sideline.range', { from, to })
  const { technical_areas: areas, bench_seats: benches } = data
  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      <Stadium3D
        stadium={stadium}
        open
        sideline={{ areas, benches }}
        className={cn('xl:sticky xl:top-0 xl:order-last', stadium.times.length > 0 && 'h-[30rem] xl:h-[min(44rem,calc(100vh-18rem))]')}
      />
      <div className="grid gap-4">
        <Section title={t('sideline.above')} description={t('sideline.aboveHint')}>
          <SidelineDrawing areas={areas} benches={benches} />
        </Section>
        <Section title={t('technicalAreas.title')} description={t('technicalAreas.hint')}>
          <Teams known={!!areas}>
            {(team) => {
              const { along, off } = areaOf(areas!, team)
              return (
                <Facts
                  items={[
                    [t('sideline.along'), range(place(along[0], 1), place(along[1], 1))],
                    [t('sideline.off'), range(meters(off[0], 1), meters(off[1], 1))],
                  ]}
                />
              )
            }}
          </Teams>
        </Section>
        <Section title={t('benchSeats.title')} description={t('benchSeats.hint')}>
          <Teams known={!!benches}>
            {(team) => {
              const bench = benchOf(benches!, team * 5)
              return (
                <Facts
                  items={[
                    [t('benchSeats.along'), bench.along.map((x) => place(x, 2)).join(' · ')],
                    [t('sideline.off'), meters(bench.off, 2)],
                    [t('benchSeats.height'), meters(bench.height, 2)],
                  ]}
                />
              )
            }}
          </Teams>
        </Section>
      </div>
    </div>
  )
}

function Teams({ known, children }: { known: boolean; children: (team: number) => ReactNode }) {
  const { t } = useI18n()
  if (!known) return <p className="text-sm text-muted-foreground">{t('sideline.none')}</p>
  return (
    <div className="grid gap-5">
      {TEAMS.map(({ key, fill }, team) => (
        <div key={key} className="grid content-start gap-3">
          <p className="flex items-center gap-2 text-sm font-medium">
            <svg className="size-3" viewBox="0 0 10 10" aria-hidden>
              <rect width="10" height="10" rx="2" className={fill} />
            </svg>
            {t(`sideline.${key}`)}
          </p>
          {children(team)}
        </div>
      ))}
    </div>
  )
}
