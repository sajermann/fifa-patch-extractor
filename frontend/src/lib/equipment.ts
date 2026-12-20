import type { EquipmentKind } from '@/api/types'

/** The kit fonts share one list page (as the FIFA 14 Studio's Fonts): /fonts, ?type=name for the name fonts. */
const FONT_PATH: Partial<Record<EquipmentKind, string>> = { number_fonts: 'number', name_fonts: 'name' }

/** The page of an equipment or look list, or of one of its items. */
export function equipmentPath(kind: EquipmentKind, id?: number): string {
  const font = FONT_PATH[kind]
  if (font) return id === undefined ? `/fonts${font === 'name' ? '?type=name' : ''}` : `/fonts/${font}/${id}`
  return id === undefined ? `/${kind}` : `/${kind}/${id}`
}

/** The menu entry of a list (the fonts' two lists are one entry). */
export function equipmentNav(kind: EquipmentKind): string {
  return kind === 'number_fonts' || kind === 'name_fonts' ? 'fonts' : kind
}
