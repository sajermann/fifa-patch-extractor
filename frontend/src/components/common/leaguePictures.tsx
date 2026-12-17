import { Section } from '@/components/common/detail'
import { LeagueImage, type LeagueImageKind } from '@/components/common/pictures'
import { useI18n, type MessageKey } from '@/i18n'
import { cn } from '@/lib/utils'

/** The league's pictures the game reads (fpx.fifa14.LEAGUE_IMAGES), each with its version for dark backgrounds:
 * [kind, width, height]. The FIFA 14 Studio's league Images tab shows the same grid. */
export const LEAGUE_PICTURES = [
  ['logo', 256, 256],
  ['banner', 512, 128],
  ['small', 256, 256],
  ['tiny', 256, 64],
] as const

const CHECKER = 'bg-[repeating-conic-gradient(var(--muted)_0_25%,transparent_0_50%)] bg-[length:16px_16px]'

/** Every picture of the league in a grid: the light version and the dark one side by side, each on its background
 * (a checkerboard shows the transparency; dark = the dark background the game draws it on). */
export function LeaguePictures({ id, images }: { id: number; images: string[] }) {
  const { t } = useI18n()
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {LEAGUE_PICTURES.flatMap(([kind, width, height]) =>
        [false, true].map((dark) => {
          const key = (dark ? `${kind}_dark` : kind) as LeagueImageKind
          const has = images.includes(key)
          return (
            <Section
              key={key}
              title={dark ? `${t(`leaguePicture.${kind}` as MessageKey)} · ${t('leaguePicture.dark')}` : t(`leaguePicture.${kind}` as MessageKey)}
              description={`${width} × ${height}`}
            >
              <div className={cn('flex h-40 items-center justify-center rounded-md border p-2', dark ? 'bg-neutral-900' : CHECKER)}>
                {has ? (
                  <LeagueImage id={id} kind={key} className="max-h-full max-w-full object-contain" />
                ) : (
                  <span className={cn('text-sm', dark ? 'text-neutral-400' : 'text-muted-foreground')}>
                    {t(dark && images.includes(kind) ? 'leaguePicture.sameAsLight' : 'leaguePicture.none')}
                  </span>
                )}
              </div>
            </Section>
          )
        }),
      )}
    </div>
  )
}
