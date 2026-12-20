import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { api } from '@/api/client'
import { AppShell, RequireSource } from '@/components/layout/AppShell'
import { I18nProvider, useI18n } from '@/i18n'
import { flushNotifications, onNotificationsChanged } from '@/lib/notify'
import { ThemeProvider } from '@/lib/theme'
import { ExportPage } from '@/pages/ExportPage'
import { LeaguePage } from '@/pages/LeaguePage'
import { LeaguesPage } from '@/pages/LeaguesPage'
import { NationPage } from '@/pages/NationPage'
import { NationsPage } from '@/pages/NationsPage'
import { PlayerPage } from '@/pages/PlayerPage'
import { PlayersPage } from '@/pages/PlayersPage'
import { NotificationsPage } from '@/pages/NotificationsPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { StadiumPage } from '@/pages/StadiumPage'
import { AdboardPage } from '@/pages/AdboardPage'
import { AdboardsPage } from '@/pages/AdboardsPage'
import { EquipmentDetailPage } from '@/pages/EquipmentDetailPage'
import { EquipmentPage } from '@/pages/EquipmentPage'
import { FontsPage } from '@/pages/FontsPage'
import { FormationPage } from '@/pages/FormationPage'
import { FormationsPage } from '@/pages/FormationsPage'
import { StadiumsPage } from '@/pages/StadiumsPage'
import { SourcePage } from '@/pages/SourcePage'
import { TeamPage } from '@/pages/TeamPage'
import { TeamsPage } from '@/pages/TeamsPage'
import { useStatus } from '@/state/queries'

const queryClient = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } } })

/** The interface language saved in the backend wins when the app opens; the first choice is saved there. */
function LanguageSync() {
  const { lang, setLang } = useI18n()
  const config = useStatus().data?.config
  const applied = useRef(false)
  useEffect(() => {
    if (!config || applied.current) return
    applied.current = true
    if (config.language && config.language !== lang) setLang(config.language)
    else if (!config.language) void api.saveSettings({ language: lang }).catch(() => undefined)
  }, [config, lang, setLang])
  return null
}

/** The bell and the notifications page refresh whenever a toast reaches the backend; the ones queued while the
 * backend was down are sent as soon as the app talks to it again. */
function NotificationsSync() {
  useEffect(() => {
    void flushNotifications()
    return onNotificationsChanged(() => void queryClient.invalidateQueries({ queryKey: ['notifications'] }))
  }, [])
  return null
}

function Home() {
  const source = useStatus().data?.source
  if (!source) return null
  return <Navigate to={source.state === 'empty' || source.state === 'error' ? '/source' : '/leagues'} replace />
}

export default function App() {
  return (
    <ThemeProvider>
      <I18nProvider>
        <QueryClientProvider client={queryClient}>
          <TooltipProvider>
            <LanguageSync />
            <NotificationsSync />
            <BrowserRouter>
              <Routes>
                <Route element={<AppShell />}>
                  <Route index element={<Home />} />
                  <Route path="source" element={<SourcePage />} />
                  <Route path="settings" element={<SettingsPage />} />
                  <Route path="notifications" element={<NotificationsPage />} />
                  <Route path="export" element={<ExportPage />} />
                  <Route element={<RequireSource />}>
                    <Route path="nations" element={<NationsPage />} />
                    <Route path="nations/:id" element={<NationPage />} />
                    <Route path="leagues" element={<LeaguesPage />} />
                    <Route path="leagues/:id" element={<LeaguePage />} />
                    <Route path="teams" element={<TeamsPage />} />
                    <Route path="teams/:id" element={<TeamPage />} />
                    <Route path="players" element={<PlayersPage />} />
                    <Route path="players/:id" element={<PlayerPage />} />
                    <Route path="stadiums" element={<StadiumsPage />} />
                    <Route path="adboards" element={<AdboardsPage />} />
                    <Route path="adboards/:name" element={<AdboardPage />} />
                    <Route path="formations" element={<FormationsPage />} />
                    <Route path="formations/:id" element={<FormationPage />} />
                    <Route path="boots" element={<EquipmentPage key="boots" kind="boots" />} />
                    <Route path="boots/:id" element={<EquipmentDetailPage kind="boots" />} />
                    <Route path="gloves" element={<EquipmentPage key="gloves" kind="gloves" />} />
                    <Route path="gloves/:id" element={<EquipmentDetailPage kind="gloves" />} />
                    <Route path="balls" element={<EquipmentPage key="balls" kind="balls" />} />
                    <Route path="balls/:id" element={<EquipmentDetailPage kind="balls" />} />
                    <Route path="eyes" element={<EquipmentPage key="eyes" kind="eyes" />} />
                    <Route path="eyes/:id" element={<EquipmentDetailPage kind="eyes" />} />
                    <Route path="hair" element={<EquipmentPage key="hair" kind="hair" />} />
                    <Route path="hair/:id" element={<EquipmentDetailPage kind="hair" />} />
                    <Route path="beards" element={<EquipmentPage key="beards" kind="beards" />} />
                    <Route path="beards/:id" element={<EquipmentDetailPage kind="beards" />} />
                    <Route path="fonts" element={<FontsPage />} />
                    <Route path="fonts/number/:id" element={<EquipmentDetailPage key="number_fonts" kind="number_fonts" />} />
                    <Route path="fonts/name/:id" element={<EquipmentDetailPage key="name_fonts" kind="name_fonts" />} />
                    <Route path="stadiums/:id" element={<StadiumPage />} />
                  </Route>
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Route>
              </Routes>
            </BrowserRouter>
            <Toaster richColors position="bottom-right" />
          </TooltipProvider>
        </QueryClientProvider>
      </I18nProvider>
    </ThemeProvider>
  )
}
