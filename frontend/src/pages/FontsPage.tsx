import { useNavigate, useSearchParams } from 'react-router-dom'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useI18n } from '@/i18n'
import { equipmentPath } from '@/lib/equipment'
import { EquipmentPage } from './EquipmentPage'

/** The kit fonts, numbers and names on one page (as the FIFA 14 Studio's Fonts): the list of the boots with the
 * font's type beside the filters. */
export function FontsPage() {
  const { t } = useI18n()
  const navigate = useNavigate()
  const kind = useSearchParams()[0].get('type') === 'name' ? 'name_fonts' : 'number_fonts'
  const switcher = (
    <Select value={kind} onValueChange={(v) => navigate(equipmentPath(v as typeof kind))}>
      <SelectTrigger className="w-40">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value="number_fonts">{t('fonts.typeNumber')}</SelectItem>
        <SelectItem value="name_fonts">{t('fonts.typeName')}</SelectItem>
      </SelectContent>
    </Select>
  )
  return <EquipmentPage key={kind} kind={kind} switcher={switcher} />
}
