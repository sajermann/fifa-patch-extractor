import { useI18n } from '@/i18n'

// Where the coaches stand and the substitutes sit (backend: fpx.attribdb and fpx.bench_seats). The coaches'
// value is [x1, y1, x2, y2] of each area (areaAt: which is of which team); the substitutes' is [x1, x2, x3, z, y] of the home
// team, then of the away one: cm of the game, along the sideline from the middle, across the pitch (the sideline is at
// 3400, the benches' side usually the negative one) and up. The screen shows meters, seen from above like the 3D preview.

const SIDELINE = 3400
const HALF_LENGTH = 52.5 // m: to the end of the pitch
const STRIP = 12 // m shown off the sideline (more when something is farther)
const SEATS = 3
export const TEAMS = [
  { key: 'home', fill: 'fill-sky-500/70 stroke-sky-300' },
  { key: 'away', fill: 'fill-orange-500/70 stroke-orange-300' },
] as const

export interface Area {
  /** m along the sideline, left to right on the screen (0 = the middle of the pitch) */
  along: [number, number]
  /** m from the sideline (negative = on the pitch) */
  off: [number, number]
}

export interface Bench {
  /** m along the sideline of each substitute, left to right on the screen */
  along: number[]
  off: number
  /** m from the pitch's level to the floor of the bench */
  height: number
}

const side = (v: number) => (v < 0 ? -1 : 1)

/** Where a team's area is in the value: the first one is at the bigger x, so with the benches on the negative side it is
 * the one in front of the away team's bench. */
export const areaAt = (value: number[], team: number) => (value[1] < 0 ? 1 - team : team) * 4

export function areaOf(value: number[], team: number): Area {
  const at = areaAt(value, team)
  const [x1, y1, x2, y2] = value.slice(at, at + 4)
  const off = [y1, y2].map((y) => (side(y1) * y - SIDELINE) / 100).sort((a, b) => a - b)
  const along = [x1 / 100, x2 / 100].sort((a, b) => a - b)
  return { along: along as [number, number], off: off as [number, number] }
}

export function benchOf(value: number[], at: number): Bench {
  const z = value[at + SEATS]
  return { along: value.slice(at, at + SEATS).map((x) => x / 100), off: (Math.abs(z) - SIDELINE) / 100, height: value[at + SEATS + 1] / 100 }
}

/** The benches' side of the pitch from above, with the coaches' areas and the substitutes. */
export function SidelineDrawing({ areas, benches }: { areas: number[] | null; benches: number[] | null }) {
  const { t } = useI18n()
  const shownAreas = areas ? TEAMS.map((c, i) => ({ ...c, ...areaOf(areas, i) })) : []
  const shownBenches = benches ? TEAMS.map((c, i) => ({ ...c, ...benchOf(benches, i * 5) })) : []
  const below = benches ? benches[SEATS] > 0 : areas ? areas[1] > 0 : false // the benches are on the near side of the preview
  const strip = Math.max(STRIP, ...shownAreas.map((a) => a.off[1] + 1), ...shownBenches.map((b) => b.off + 1.5))
  const grass = 16
  const line = below ? grass : strip
  const width = 2 * HALF_LENGTH + 4
  return (
    <svg viewBox={`${-width / 2} 0 ${width} ${strip + grass}`} role="img" aria-label={t('sideline.above')} className="w-full rounded-md border bg-muted/40">
      <rect x={-HALF_LENGTH} y={below ? 0 : line} width={2 * HALF_LENGTH} height={grass} className="fill-emerald-700" />
      <g className="fill-none stroke-white/80" strokeWidth={0.25}>
        <line x1={-HALF_LENGTH} x2={HALF_LENGTH} y1={line} y2={line} />
        <line x1={0} x2={0} y1={below ? 0 : line} y2={below ? line : line + grass} />
        <line x1={-HALF_LENGTH} x2={-HALF_LENGTH} y1={below ? 0 : line} y2={below ? line : line + grass} />
        <line x1={HALF_LENGTH} x2={HALF_LENGTH} y1={below ? 0 : line} y2={below ? line : line + grass} />
      </g>
      {shownAreas.map((a) => (
        <rect key={a.key} x={a.along[0]} width={a.along[1] - a.along[0]} y={below ? line + a.off[0] : line - a.off[1]} height={a.off[1] - a.off[0]} strokeWidth={0.2} className={a.fill}>
          <title>{`${t('technicalAreas.title')}: ${t(`sideline.${a.key}`)}`}</title>
        </rect>
      ))}
      {shownBenches.flatMap((b) =>
        b.along.map((x, i) => (
          <circle key={`${b.key}-${i}`} cx={x} cy={below ? line + b.off : line - b.off} r={0.45} strokeWidth={0.15} className={b.fill}>
            <title>{`${t('benchSeats.title')}: ${t(`sideline.${b.key}`)}`}</title>
          </circle>
        )),
      )}
    </svg>
  )
}
