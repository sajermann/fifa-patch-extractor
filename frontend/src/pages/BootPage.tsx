import { useQuery } from '@tanstack/react-query'
import { Info } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '@/api/client'
import { BasketButton, Facts, Section } from '@/components/common/detail'
import { EquipmentImage } from '@/components/common/pictures'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { useI18n } from '@/i18n'
import { BackButton, usePageLabel } from '@/lib/back'
import { useBasketOp, useToken } from '@/state/queries'

const BootPreview = lazy(() => import('@/components/common/BootPreview'))

/** A game boot, laid out like the Studios' boot editor with the source data and files. */
export function BootPage() {
  const { t } = useI18n()
  const id = Number(useParams().id)
  const token = useToken()
  const { data, error } = useQuery({
    queryKey: ['boots', token, id],
    queryFn: () => api.boot(id),
    enabled: !!token,
  })
  const op = useBasketOp()
  const name = data?.name ?? t('equipment.unnamed', { code: id })
  usePageLabel(data ? name : undefined)
  const back = <BackButton fallback={{ to: '/boots', label: t('nav.boots') }} />

  if (!data) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        {error ? <p className="text-sm text-destructive">{error.message}</p> : <LoadingBlock />}
      </div>
    )
  }

  const zoomLabel = t('boots.zoom', { name })
  return (
    <div className="flex flex-col gap-4 xl:h-full">
      {back}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          <EquipmentImage kind="boots" code={id} size={128} alt={name} zoomLabel={zoomLabel} className="h-10 w-20 rounded bg-muted" />
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            <h1 className="min-w-0 text-2xl font-semibold break-words">{name}</h1>
            <span className="shrink-0 text-sm text-muted-foreground tabular-nums">{t('col.id')} {id}</span>
          </div>
        </div>
        <BasketButton
          inside={data.in_basket}
          busy={op.isPending}
          onToggle={() => op.mutate({ op: data.in_basket ? 'remove_equipment' : 'add_equipment', args: { kind: 'boots', id } })}
        />
      </div>

      <div className="flex flex-col gap-4 xl:min-h-0 xl:flex-1 xl:flex-row">
        <div className="flex min-w-0 flex-col gap-4 xl:min-h-0 xl:flex-1">
          <Section className="shrink-0" title={t('equipment.data')}>
            <Facts items={[[t('equipment.name'), data.name]]} />
            {data.listed && (
              <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
                <Info className="mt-0.5 size-3.5 shrink-0" />
                {t('boots.listedNote')}
              </p>
            )}
          </Section>

          <Section className="shrink-0" title={t('boots.files')}>
            <Facts items={[
              [t('boots.mesh'), data.mesh],
              [t('boots.texture'), data.textures.length ? (
                <ul>{data.textures.map((file) => <li key={file}>{file}</li>)}</ul>
              ) : null],
            ]} />
          </Section>

          <Section scroll className="xl:min-h-48 xl:flex-1" title={t('boots.wearers')} description={t('boots.wearersOriginal', { count: data.wearers })}>
            {data.players.length ? (
              <ul className="grid gap-1 text-sm sm:grid-cols-2 xl:grid-cols-3">
                {data.players.map((player) => (
                  <li key={player.id} className="truncate">
                    <Link to={`/players/${player.id}?tab=accessories`} className="underline-offset-4 hover:underline focus-visible:underline">
                      {player.name}
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">{t('boots.noWearers')}</p>
            )}
          </Section>
        </div>

        <div className="order-first flex min-w-0 flex-col gap-4 xl:order-none xl:min-h-0 xl:flex-1">
          <Section className="shrink-0" title={t('boots.thumbnail')}>
            <div className="flex h-40 items-center justify-center rounded-lg bg-gradient-to-b from-muted to-background">
              <EquipmentImage kind="boots" code={id} alt={name} zoomLabel={zoomLabel} className="h-40 max-w-full" />
            </div>
          </Section>
          <div className="flex min-w-0 flex-col overflow-hidden rounded-xl border bg-card xl:min-h-64 xl:flex-1">
            <div className="aspect-[4/3] max-h-[50vh] w-full bg-gradient-to-b from-muted to-background xl:aspect-auto xl:max-h-none xl:min-h-0 xl:flex-1">
              <Suspense fallback={<LoadingBlock />}>
                <BootPreview key={`${token}/${id}`} code={id} token={token} />
              </Suspense>
            </div>
            <p className="px-4 py-2 text-center text-xs text-muted-foreground" title={t('equipment.previewControls')}>
              {t('boots.previewLabel')}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
