import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Loader2, Upload } from 'lucide-react'
import { useRef } from 'react'
import { api, selectionFileUrl } from '@/api/client'
import type { SavedSelection } from '@/api/types'
import { Section } from '@/components/common/detail'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n'
import { toast } from '@/lib/notify'

/** "3 countries · 2 leagues · …" of a saved selection, as the header counts the basket. */
export const selectionCounts = (s: SavedSelection, t: ReturnType<typeof useI18n>['t']) =>
  !s.counted ? t('selections.countsPicked', { nations: s.nations ?? 0, leagues: s.leagues, teams: s.teams, players: s.players }) : t('selections.counts', { looks: (s.eyes ?? 0) + (s.hair ?? 0) + (s.beards ?? 0) + (s.number_fonts ?? 0) + (s.name_fonts ?? 0), boots: s.boots ?? 0, gloves: s.gloves ?? 0, balls: s.balls ?? 0, adboards: s.adboards ?? 0, formations: s.formations ?? 0, stadiums: s.stadiums ?? 0, nations: s.nations ?? 0, leagues: s.leagues, teams: s.teams, players: s.players })

/** Asks before a saved selection is lost: deleted, or replaced by what is in the basket. */
export function SelectionConfirmDialog({ asked, busy, onClose, onConfirm }: {
  asked: { action: 'delete' | 'replace'; selection: SavedSelection } | null
  busy: boolean
  onClose: () => void
  onConfirm: () => void
}) {
  const { t } = useI18n()
  const name = asked?.selection.name ?? ''
  const replacing = asked?.action === 'replace'
  return (
    <AlertDialog open={!!asked} onOpenChange={(open) => !open && !busy && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle className="break-words">{t(replacing ? 'selections.replaceTitle' : 'selections.deleteTitle', { name })}</AlertDialogTitle>
          <AlertDialogDescription>{t(replacing ? 'selections.replaceDescription' : 'selections.deleteDescription')}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={busy}>{t('common.cancel')}</AlertDialogCancel>
          <Button variant={replacing ? 'default' : 'destructive'} onClick={onConfirm} disabled={busy}>
            {busy && <Loader2 className="animate-spin" />} {t(replacing ? 'selections.replace' : 'common.delete')}
          </Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

/** The saved selections as files: download one, or upload one downloaded here or on another computer. */
export function SelectionFilesSection() {
  const { t } = useI18n()
  const qc = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const { data, error } = useQuery({ queryKey: ['selections'], queryFn: api.selections })
  const upload = useMutation({
    mutationFn: api.importSelection,
    onSuccess: (s) => {
      toast.success(t('selections.uploaded', { name: s.name }))
      void qc.invalidateQueries({ queryKey: ['selections'] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <Section
      title={t('selections.title')}
      description={t('selections.filesHint')}
      action={
        <Button variant="outline" disabled={upload.isPending} onClick={() => input.current?.click()}>
          {upload.isPending ? <Loader2 className="animate-spin" /> : <Upload />} {t('selections.upload')}
        </Button>
      }
    >
      <input
        ref={input}
        type="file"
        accept=".json,application/json"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0]
          e.target.value = ''
          if (file) upload.mutate(file)
        }}
      />
      <ul className="max-h-80 space-y-2 overflow-auto">
        {data?.map((s) => (
          <li key={s.id} className="flex items-center gap-3 rounded border p-2 text-sm">
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{s.name}</p>
              <p className="text-xs text-muted-foreground">{selectionCounts(s, t)}</p>
            </div>
            <Button size="sm" variant="outline" asChild>
              <a href={selectionFileUrl(s.id)} download>
                <Download /> {t('export.download')}
              </a>
            </Button>
          </li>
        ))}
        {data && !data.length && <li className="text-sm text-muted-foreground">{t('selections.filesEmpty')}</li>}
        {error && <li className="text-sm text-destructive">{error.message}</li>}
      </ul>
    </Section>
  )
}
