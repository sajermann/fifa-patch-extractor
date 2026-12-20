import { useQuery } from '@tanstack/react-query'
import { Info } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, query } from '@/api/client'
import { isFont, isLook, type EquipmentKind } from '@/api/types'
import { BasketButton, Facts, Section } from '@/components/common/detail'
import { FontPreview } from '@/components/common/FontPreview'
import { EquipmentImage } from '@/components/common/pictures'
import { LoadingBlock } from '@/components/layout/LoadingBlock'
import { useI18n, type MessageKey } from '@/i18n'
import { BackButton, usePageLabel } from '@/lib/back'
import { equipmentNav, equipmentPath } from '@/lib/equipment'
import { useBasketOp, useToken } from '@/state/queries'

const EquipmentPreview = lazy(() => import('@/components/common/EquipmentPreview'))
const KitPreview = lazy(() => import('@/components/common/KitPreview'))
const NO_KIT = { jersey: null, shorts: null, jerseyPrint: null, shortsPrint: null, collar: 0, goalkeeper: false }
const BEARD_COLOR = 1

function EyeTexturePreview({ code, token }: { code: number; token: string }) {
  const { t } = useI18n()
  const [failed, setFailed] = useState<string>()
  const src = `/api/preview/texture/eyes/${code}.png${query({ v: token })}`
  return (
    <div className="flex size-full items-center justify-center p-4">
      {failed === src ? (
        <p className="text-center text-sm text-muted-foreground">{t('eyes.previewFailed')}</p>
      ) : (
        <img src={src} alt={t('eyes.previewLabel')} className="aspect-square max-h-full max-w-full rounded-md object-contain [image-rendering:pixelated]" onError={() => setFailed(src)} />
      )}
    </div>
  )
}

/** The Studio's equipment detail and previews, using the Extractor's source files. */
export function EquipmentDetailPage({ kind }: { kind: EquipmentKind }) {
  const { t } = useI18n()
  const id = Number(useParams().id)
  const token = useToken()
  const { data, error } = useQuery({
    queryKey: [kind, token, id],
    queryFn: () => api.equipmentDetail(kind, id),
    enabled: !!token,
  })
  const op = useBasketOp()
  const look = isLook(kind)
  const font = isFont(kind)
  const name = data?.name ?? t(`${kind}.itemName` as MessageKey, { code: id })
  usePageLabel(data ? name : undefined)
  const back = <BackButton fallback={{ to: equipmentPath(kind), label: t(`nav.${equipmentNav(kind)}` as MessageKey) }} />

  if (!data) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        {error ? <p className="text-sm text-destructive">{error.message}</p> : <LoadingBlock />}
      </div>
    )
  }

  const zoomLabel = t('equipment.zoom', { name })
  const teams = 'teams' in data
  const users = teams ? data.teams : data.players
  const note = kind === 'gloves'
    ? t('gloves.onlyGoalkeepersRule')
    : kind === 'boots' && data.listed ? t('boots.listedNote')
      : kind === 'eyes' || kind === 'hair' || kind === 'beards' ? t(`${kind}.genericRule`) : null
  const fileFacts: [string, React.ReactNode][] = 'file_names' in data
    ? [
        [t('equipment.fileList'), <ul key="f" className="font-mono text-xs">{data.file_names.map((file) => <li key={file} className="break-all">{file}</li>)}</ul>],
        ...(data.colors ? [[t('number_fonts.colors'), data.colors.join(', ')] as [string, React.ReactNode]] : []),
      ]
    : [
        [t('equipment.mesh'), data.mesh],
        [t('equipment.texture'), data.textures.length ? <ul>{data.textures.map((file) => <li key={file}>{file}</li>)}</ul> : null],
      ]
  return (
    <div className="flex flex-col gap-4 xl:h-full">
      {back}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          <EquipmentImage kind={kind} code={id} size={128} alt={name} zoomLabel={zoomLabel} className={look ? 'h-10 w-20 rounded' : 'h-10 w-20 rounded bg-muted'} />
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            <h1 className="min-w-0 text-2xl font-semibold break-words">{name}</h1>
            <span className="shrink-0 text-sm text-muted-foreground tabular-nums">{t('col.id')} {id}</span>
          </div>
        </div>
        <BasketButton
          inside={data.in_basket}
          busy={op.isPending}
          onToggle={() => op.mutate({ op: data.in_basket ? 'remove_equipment' : 'add_equipment', args: { kind, id } })}
        />
      </div>

      <div className="flex flex-col gap-4 xl:min-h-0 xl:flex-1 xl:flex-row">
        <div className="flex min-w-0 flex-col gap-4 xl:min-h-0 xl:flex-1">
          <Section className="shrink-0" title={t('equipment.data')}>
            <Facts items={[[t('equipment.name'), data.name], ...(look ? [[t('equipment.code'), id] as [string, number]] : [])]} />
            {note && (
              <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
                <Info className="mt-0.5 size-3.5 shrink-0" />
                {note}
              </p>
            )}
          </Section>

          <Section className="shrink-0" title={t('equipment.files')}>
            <Facts items={fileFacts} />
          </Section>

          <Section scroll className="xl:min-h-48 xl:flex-1" title={t(`${kind}.wearers`)} description={t(`${kind}.wearersOriginal`, { count: font ? users.length : data.wearers })}>
            {users.length ? (
              <ul className="grid gap-1 text-sm sm:grid-cols-2 xl:grid-cols-3">
                {users.map((user) => (
                  <li key={user.id} className="truncate">
                    <Link to={teams ? `/teams/${user.id}?tab=${look ? 'kits' : 'other'}` : `/players/${user.id}?tab=${look ? 'look' : 'accessories'}`} className="underline-offset-4 hover:underline focus-visible:underline">
                      {user.name}
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">{t(`${kind}.noWearers`)}</p>
            )}
          </Section>
        </div>

        <div className="order-first flex min-w-0 flex-col gap-4 xl:order-none xl:min-h-0 xl:flex-1">
          <Section className="shrink-0" title={t('equipment.thumbnail')}>
            <div className="flex h-40 items-center justify-center rounded-lg bg-gradient-to-b from-muted to-background">
              <EquipmentImage kind={kind} code={id} alt={name} zoomLabel={zoomLabel} className="h-40 max-w-full" />
            </div>
          </Section>
          <div className="flex min-w-0 flex-col overflow-hidden rounded-xl border bg-card xl:min-h-64 xl:flex-1">
            <div className="aspect-[4/3] max-h-[50vh] w-full bg-gradient-to-b from-muted to-background xl:aspect-auto xl:max-h-none xl:min-h-0 xl:flex-1">
              <Suspense fallback={<LoadingBlock />}>
                {kind === 'eyes' ? <EyeTexturePreview code={id} token={token} />
                  : kind === 'hair' || kind === 'beards' ? (
                    <KitPreview
                      key={`${kind}/${token}/${id}`}
                      kit={NO_KIT}
                      modelLook={kind === 'hair' ? { hair: id } : { face: `0_0_${BEARD_COLOR}_${id}_0_4` }}
                      initialView="face"
                    />
                  ) : font ? (
                    <FontPreview key={`${kind}/${token}/${id}`} kind={kind} code={id} token={token} colors={'font_colors' in data ? data.font_colors ?? [] : []} />
                  ) : <EquipmentPreview key={`${kind}/${token}/${id}`} kind={kind} code={id} token={token} />}
              </Suspense>
            </div>
            <p className="px-4 py-2 text-center text-xs text-muted-foreground" title={font || kind === 'eyes' ? undefined : t('equipment.previewControls')}>
              {t(look ? `${kind}.previewLabel` : 'equipment.previewLabel')}
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
