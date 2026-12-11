import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle, Play, UserCheck } from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'
import { useAppStore } from '@/stores/appStore'

export function IncidentsPage() {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState('')

  const { data: incidentsData } = useQuery({
    queryKey: ['incidents', statusFilter],
    queryFn: () => apiRequest(`/incidents?${statusFilter ? `status_filter=${encodeURIComponent(statusFilter)}` : ''}`),
  })

  const { data: detail } = useQuery({
    queryKey: ['incident-detail', selectedId],
    queryFn: () => apiRequest(`/incidents/${selectedId}`),
    enabled: !!selectedId,
  })

  const { data: reportData } = useQuery({
    queryKey: ['incidents-report'],
    queryFn: () => apiRequest('/reports/incidents'),
  })

  const actionMut = useMutation({
    mutationFn: ({ id, op, body }: { id: string; op: string; body?: any }) =>
      apiRequest(`/incidents/${id}/${op}`, { method: 'POST', body: body ? JSON.stringify(body) : undefined }),
    onSuccess: (_r, vars) => {
      queryClient.invalidateQueries({ queryKey: ['incidents'] })
      queryClient.invalidateQueries({ queryKey: ['incident-detail', vars.id] })
      pushToast({ title: `Incident ${vars.op} completed`, variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Action failed', description: err.message, variant: 'error' }),
  })

  const items = incidentsData?.items || []
  const mttr = reportData?.mttr_mttd || { mttd_minutes: 0, mttr_minutes: 0 }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Incident Management & Root Cause Analysis</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Deduplicated scraper incidents with deterministic classification, AI RCA, and controlled recovery.
          </p>
        </div>
        <div className="flex gap-3 text-xs">
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5">
            MTTD: <strong>{mttr.mttd_minutes} min</strong>
          </div>
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1.5">
            MTTR: <strong>{mttr.mttr_minutes} min</strong>
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-navy-900 px-2.5 py-1.5"
          >
            <option value="">All Statuses</option>
            {['Open', 'Acknowledged', 'Investigating', 'Recovering', 'Awaiting Manual Action', 'Resolved', 'Closed'].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
      </div>

      <Card title={`Incidents (${items.length})`}>
        {items.length === 0 ? (
          <EmptyState icon={<AlertTriangle className="h-8 w-8" />} title="No incidents recorded" description="All scrapers are operating normally." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Scraper</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Severity</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Occurrences</th>
                  <th className="py-2 pr-3">Last Seen</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {items.map((inc: any) => (
                  <tr key={inc.incident_id} className={selectedId === inc.incident_id ? 'bg-cyan-500/10' : ''}>
                    <td className="py-2.5 pr-3">
                      <button onClick={() => setSelectedId(inc.incident_id)} className="font-semibold hover:text-cyan-400 text-left">
                        {inc.title}
                      </button>
                    </td>
                    <td className="py-2.5 pr-3">{inc.scraper_name}</td>
                    <td className="py-2.5 pr-3 font-mono">{inc.error_category}</td>
                    <td className="py-2.5 pr-3"><StatusBadge status={inc.severity} /></td>
                    <td className="py-2.5 pr-3"><StatusBadge status={inc.status} /></td>
                    <td className="py-2.5 pr-3">{inc.occurrence_count}</td>
                    <td className="py-2.5 pr-3">{formatLocalTime(inc.last_occurrence_at)}</td>
                    <td className="py-2.5">
                      <div className="flex gap-1">
                        <Button size="sm" variant="secondary" onClick={() => actionMut.mutate({ id: inc.incident_id, op: 'acknowledge' })}>
                          <UserCheck className="h-3 w-3" />
                        </Button>
                        <Button size="sm" variant="primary" onClick={() => actionMut.mutate({ id: inc.incident_id, op: 'retry' })}>
                          <Play className="h-3 w-3" />
                        </Button>
                        <Button size="sm" variant="success" onClick={() => actionMut.mutate({ id: inc.incident_id, op: 'resolve', body: { resolution_notes: 'Resolved via UI' } })}>
                          <CheckCircle className="h-3 w-3" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {detail && (
        <Card title={`Incident Detail: ${detail.title}`} subtitle={`Category: ${detail.error_category} • Owner: ${detail.assigned_owner || 'Unassigned'}`}>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="space-y-2">
              <div className="font-semibold">Description & Evidence</div>
              <p className="rounded bg-slate-100 dark:bg-navy-950 p-3">{detail.description}</p>
              <pre className="rounded bg-slate-100 dark:bg-navy-950 p-3 overflow-x-auto max-h-48 text-[11px]">
                {JSON.stringify(detail.supporting_evidence, null, 2)}
              </pre>
            </div>
            <div className="space-y-2">
              <div className="font-semibold">AI Root Cause Analysis</div>
              {detail.ai_analysis ? (
                <div className="rounded bg-slate-100 dark:bg-navy-950 p-3 space-y-2">
                  <div><strong>Summary:</strong> {detail.ai_analysis.incident_summary}</div>
                  <div><strong>Possible Root Cause:</strong> {detail.ai_analysis.possible_root_cause}</div>
                  <div><strong>Recommended Resolution:</strong> {detail.ai_analysis.recommended_resolution}</div>
                  {detail.ai_analysis.suggested_selector_fix && (
                    <div><strong>Developer Suggestion (Review Only):</strong> <code>{detail.ai_analysis.suggested_selector_fix}</code></div>
                  )}
                </div>
              ) : (
                <p className="text-slate-400">Handled deterministically (or no external AI provider configured).</p>
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
