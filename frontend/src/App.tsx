import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppLayout } from '@/layouts/AppLayout'
import { LoginPage } from '@/pages/LoginPage'
import { MainDashboard } from '@/dashboards/MainDashboard'
import { AgentCenterPage } from '@/pages/AgentCenterPage'
import { ActivityTimelinePage } from '@/pages/ActivityTimelinePage'
import { DataCleaningDashboard } from '@/dashboards/DataCleaningDashboard'
import { ValidationRulesPage } from '@/pages/ValidationRulesPage'
import { ReviewQueuePage } from '@/pages/ReviewQueuePage'
import { ScraperMonitoringDashboard } from '@/dashboards/ScraperMonitoringDashboard'
import { IncidentsPage } from '@/pages/IncidentsPage'
import { AdminPage, AutomationPage, ReportsPage } from '@/pages/AutomationReportsAdminPages'
import { useAppStore } from '@/stores/appStore'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
})

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const token = useAppStore((s) => s.token)
  if (!token) return <Navigate to="/login" replace />
  return <>{children}</>
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<MainDashboard />} />
            <Route path="agents" element={<AgentCenterPage />} />
            <Route path="timeline" element={<ActivityTimelinePage />} />

            <Route path="cleaning" element={<DataCleaningDashboard view="overview" />} />
            <Route path="cleaning/new" element={<DataCleaningDashboard view="new" />} />
            <Route path="cleaning/profiling" element={<DataCleaningDashboard view="profiling" />} />
            <Route path="cleaning/jobs" element={<DataCleaningDashboard view="jobs" />} />
            <Route path="cleaning/quality" element={<DataCleaningDashboard view="quality" />} />
            <Route path="cleaning/sources" element={<ValidationRulesPage view="sources" />} />
            <Route path="cleaning/rules" element={<ValidationRulesPage view="rules" />} />
            <Route path="cleaning/templates" element={<ValidationRulesPage view="templates" />} />
            <Route path="cleaning/reviews" element={<ReviewQueuePage initialSection="reviews" />} />
            <Route path="cleaning/duplicates" element={<ReviewQueuePage initialSection="duplicates" />} />
            <Route path="cleaning/dictionary" element={<ReviewQueuePage initialSection="dictionary" />} />

            <Route path="scrapers" element={<ScraperMonitoringDashboard view="overview" />} />
            <Route path="scrapers/registry" element={<ScraperMonitoringDashboard view="registry" />} />
            <Route path="scrapers/live" element={<ScraperMonitoringDashboard view="live" />} />
            <Route path="scrapers/executions" element={<ScraperMonitoringDashboard view="executions" />} />
            <Route path="scrapers/logs" element={<ScraperMonitoringDashboard view="logs" />} />
            <Route path="scrapers/recovery" element={<ScraperMonitoringDashboard view="recovery" />} />
            <Route path="incidents" element={<IncidentsPage />} />

            <Route path="automation/workflows" element={<AutomationPage view="workflows" />} />
            <Route path="automation/webhooks" element={<AutomationPage view="webhooks" />} />
            <Route path="automation/events" element={<AutomationPage view="events" />} />

            <Route path="reports/daily" element={<ReportsPage view="daily" />} />
            <Route path="reports/exports" element={<ReportsPage view="exports" />} />

            <Route path="admin/ai-providers" element={<AdminPage section="ai" />} />
            <Route path="admin/notifications" element={<AdminPage section="notifications" />} />
            <Route path="admin/users" element={<AdminPage section="users" />} />
            <Route path="admin/audit" element={<AdminPage section="audit" />} />
            <Route path="admin/settings" element={<AdminPage section="settings" />} />
            <Route path="admin/health" element={<AdminPage section="health" />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
