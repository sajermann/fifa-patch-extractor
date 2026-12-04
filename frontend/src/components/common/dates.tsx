import { useI18n } from '@/i18n'

/** A date (ISO 8601) in the interface language: day and time, short. */
export function useDateText() {
  const { lang } = useI18n()
  return (iso?: string | null) => {
    if (!iso) return ''
    const date = new Date(iso)
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleString(lang, { dateStyle: 'short', timeStyle: 'short' })
  }
}
