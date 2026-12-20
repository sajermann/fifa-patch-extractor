import { useState } from 'react'
import { query } from '@/api/client'
import type { FontColor, FontKind } from '@/api/types'
import { Input } from '@/components/ui/input'
import { useI18n } from '@/i18n'

/** The color painted in the number file, with unreadable colors crossed out. */
function Swatch({ rgb, title }: { rgb: FontColor['rgb']; title?: string }) {
  return (
    <span title={title} className="inline-block size-3.5 shrink-0 rounded-sm border" style={{
      background: rgb ? `rgb(${rgb.join(',')})` : 'linear-gradient(to top right, transparent 45%, gray 45%, gray 55%, transparent 55%)',
    }} />
  )
}

export function FontSwatches({ colors }: { colors: FontColor[] }) {
  const { t } = useI18n()
  if (!colors.length) return <span>—</span>
  return (
    <span className="flex w-40 flex-wrap gap-0.5">
      {colors.map((c) => <Swatch key={c.color} rgb={c.rgb} title={t('kit.colorN', { n: c.color })} />)}
    </span>
  )
}

function SampleImage({ src, alt, className }: { src: string; alt: string; className: string }) {
  const { t } = useI18n()
  const [failed, setFailed] = useState<string>()
  return failed === src
    ? <p className="text-xs text-muted-foreground">{t('fonts.previewFailed')}</p>
    : <img src={src} alt={alt} className={className} onError={() => setFailed(src)} />
}

/** The Studio's font preview: the ten digits in each color, or a sample typed in the name font. */
export function FontPreview({ kind, code, colors, token }: { kind: FontKind; code: number; colors: FontColor[]; token: string }) {
  const { t } = useI18n()
  const [text, setText] = useState('')
  const sample = (params: { color: number } | { text: string }) => `/api/equipment/${kind}/${code}/sample.png${query({ ...params, v: token })}`
  if (kind === 'number_fonts') {
    return (
      <ul className="size-full space-y-2 overflow-auto p-4">
        {colors.map((c) => (
          <li key={c.color} className="flex items-center gap-3">
            <span className="flex w-20 shrink-0 items-center gap-1.5 text-xs text-muted-foreground">
              <Swatch rgb={c.rgb} /> {t('kit.colorN', { n: c.color })}
            </span>
            <div className="max-w-lg min-w-0 flex-1 space-y-1">
              <SampleImage src={sample({ color: c.color })} alt="0123456789" className="aspect-[960/112] w-full rounded-md" />
              {c.missing.length > 0 && (
                <p className="text-xs text-destructive">
                  {c.missing.length === 10 ? t('number_fonts.missingAll') : t('number_fonts.missingSome', { digits: c.missing.join(', ') })}
                </p>
              )}
            </div>
          </li>
        ))}
      </ul>
    )
  }
  const lines = text.trim() ? [text.trim()] : ['ABCDEFGHIJKLM', 'NOPQRSTUVWXYZ', 'ÁÃÇÉÑÖÜ', 'abcdefghijklm']
  return (
    <div className="flex size-full flex-col gap-3 p-4">
      <Input value={text} maxLength={40} placeholder={t('name_fonts.sampleText')} aria-label={t('name_fonts.sampleText')} onChange={(e) => setText(e.target.value)} />
      <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-2 overflow-auto rounded-md bg-[rgb(38,42,48)] p-2">
        {lines.map((line) => <SampleImage key={line} src={sample({ text: line })} alt={line} className="max-h-16 max-w-full object-contain" />)}
      </div>
    </div>
  )
}
