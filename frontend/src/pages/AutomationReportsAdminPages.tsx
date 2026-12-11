import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Plus, RefreshCw, Webhook } from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'
import { useAppStore } from '@/stores/appStore'

export function AutomationPage({ view = 'workflows' }: { view?: 'workflows' | 'webhooks' | 'events' }) {
  const { data: healthData, refetch } = useQuery({
    queryKey: ['system-health'],
    queryFn: () => apiRequest('/admin/system-health'),
    enabled: view === 'events',
  })

  const { data: webhooksData, refetch: refetchWh } = useQuery({
    queryKey: ['webhook-events'],
    queryFn: () => apiRequest('/admin/webhooks?limit=50'),
    enabled: view === 'webhooks',
  })

  const workflows = [
    { file: '01_scheduled_data_cleaning.json', title: 'Scheduled Data Cleaning', trigger: 'Schedule Trigger (Every 6h)' },
    { file: '02_scraper_monitoring.json', title: 'Scraper Monitoring & Alerting', trigger: 'Schedule Trigger (Every 5m)' },
    { file: '03_scraper_to_cleaning_pipeline.json', title: 'Scraper-to-Cleaning Pipeline', trigger: 'Webhook Trigger' },
    { file: '04_daily_management_report.json', title: 'Daily Management Report', trigger: 'Daily 8AM Trigger' },
    { file: '05_incident_escalation.json', title: 'Incident Escalation SLA', trigger: 'Schedule Trigger (Every 15m)' },
    { file: '06_file_arrival_processing.json', title: 'File Arrival Processing', trigger: 'Local File Trigger' },
  ]

  if (view === 'workflows') {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">n8n Workflows</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Importable self-hosted n8n workflow definitions located in workflows/n8n/.
          </p>
        </div>
        <Card title="Available n8n Workflow JSON Templates">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            {workflows.map((w) => (
              <div key={w.file} className="rounded-lg border border-slate-200 dark:border-slate-800 p-4 space-y-1.5">
                <div className="font-semibold text-sm">{w.title}</div>
                <div className="text-slate-400">Trigger: {w.trigger}</div>
                <div className="font-mono text-[11px] text-cyan-400">workflows/n8n/{w.file}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    )
  }

  if (view === 'webhooks') {
    const whItems = webhooksData?.items || []
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold">Webhooks & Event Ingestion</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Authenticated inbound webhook endpoints and received payload log.
            </p>
          </div>
          <Button size="sm" variant="secondary" onClick={() => refetchWh()}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
        </div>

        <Card title="Registered Webhook Endpoints" action={<Webhook className="h-4 w-4 text-cyan-400" />}>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs font-mono">
            <div className="rounded bg-slate-100 dark:bg-navy-950 p-3">POST /api/v1/webhooks/scraper-completed</div>
            <div className="rounded bg-slate-100 dark:bg-navy-950 p-3">POST /api/v1/webhooks/file-arrived</div>
            <div className="rounded bg-slate-100 dark:bg-navy-950 p-3">POST /api/v1/webhooks/workflow-event</div>
          </div>
        </Card>

        <Card title={`Recent Webhook Events (${whItems.length})`}>
          {whItems.length === 0 ? (
            <EmptyState title="No webhook events received yet" description="Events sent from n8n or external scrapers appear here." />
          ) : (
            <div className="space-y-2 text-xs">
              {whItems.map((w: any) => (
                <div key={w.webhook_event_id} className="flex justify-between rounded border border-slate-800 p-3">
                  <div>
                    <div className="font-mono font-semibold">{w.event_type} ({w.source})</div>
                    <div className="text-slate-400">Key: {w.idempotency_key || '—'}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-slate-400">{formatLocalTime(w.received_at)}</span>
                    <StatusBadge status={w.status} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    )
  }

  // view === 'events'
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">Agent-to-Agent Communication</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Durable EventOutbox and idempotent cross-agent triggers (e.g., scraper.completed → data.ready).
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => refetch()}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Events
        </Button>
      </div>

      <Card title="Agent Event Bus">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
              <tr>
                <th className="py-2 pr-3">Event Type</th>
                <th className="py-2 pr-3">Source Agent</th>
                <th className="py-2 pr-3">Target Agent</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {(healthData?.agent_events || []).map((ev: any) => (
                <tr key={ev.event_id}>
                  <td className="py-2 pr-3 font-mono">{ev.event_type}</td>
                  <td className="py-2 pr-3">{ev.source}</td>
                  <td className="py-2 pr-3">{ev.target || '*'}</td>
                  <td className="py-2 pr-3"><StatusBadge status={ev.status} /></td>
                  <td className="py-2">{formatLocalTime(ev.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

export function ReportsPage({ view = 'daily' }: { view?: 'daily' | 'exports' }) {
  const pushToast = useAppStore((s) => s.pushToast)
  const { data: daily } = useQuery({ queryKey: ['report-daily'], queryFn: () => apiRequest('/reports/daily-summary'), enabled: view === 'daily' })
  const { data: dq } = useQuery({ queryKey: ['report-dq'], queryFn: () => apiRequest('/reports/data-quality'), enabled: view === 'daily' })
  const { data: ai } = useQuery({ queryKey: ['report-ai'], queryFn: () => apiRequest('/reports/ai-usage'), enabled: view === 'daily' })
  const { data: exportsData } = useQuery({ queryKey: ['exports-all'], queryFn: () => apiRequest('/cleaning/exports/all'), enabled: view === 'exports' })

  const handleDownload = async (jobId: string, fileName: string) => {
    const token = useAppStore.getState().token
    const resp = await fetch(`/api/v1/cleaning/jobs/${jobId}/export?file_name=${encodeURIComponent(fileName)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!resp.ok) {
      pushToast({ title: 'Export download failed', variant: 'error' })
      return
    }
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = fileName
    a.click()
    URL.revokeObjectURL(url)
  }

  if (view === 'exports') {
    const exportsList = exportsData?.items || []
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Export Center</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Download formula-injection-protected Cleaned Data, Rejected Records, Review Queues, Duplicate Reports, and Audit Workbooks.
          </p>
        </div>
        <Card title={`Generated Export Files (${exportsList.length})`}>
          {exportsList.length === 0 ? (
            <EmptyState title="No exports generated yet" description="Run a Data Cleaning job to generate downloadable Excel/CSV/JSON reports." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">File Name</th>
                    <th className="py-2 pr-3">Job</th>
                    <th className="py-2 pr-3">Format</th>
                    <th className="py-2 pr-3">Records</th>
                    <th className="py-2 pr-3">Created</th>
                    <th className="py-2">Download</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {exportsList.map((ex: any) => (
                    <tr key={ex.export_id}>
                      <td className="py-2 pr-3 font-semibold">{ex.file_name}</td>
                      <td className="py-2 pr-3">{ex.job_name}</td>
                      <td className="py-2 pr-3 font-mono uppercase">{ex.export_type}</td>
                      <td className="py-2 pr-3">{ex.record_count}</td>
                      <td className="py-2 pr-3">{formatLocalTime(ex.created_at)}</td>
                      <td className="py-2">
                        <Button size="sm" variant="secondary" onClick={() => handleDownload(ex.job_id, ex.file_name)}>
                          <Download className="h-3 w-3" /> Download
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Daily & Summary Operational Reports</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Consolidated data quality, scraper reliability, MTTD/MTTR, and AI cost analytics.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-xs">
        <Card className="!p-0">
          <div className="text-slate-400">Processed Records</div>
          <div className="text-lg font-bold">{daily?.summary?.total_processed_records ?? 0}</div>
        </Card>
        <Card className="!p-0">
          <div className="text-slate-400">Avg Quality Score</div>
          <div className="text-lg font-bold text-emerald-400">{daily?.summary?.overall_quality_score ?? 0}%</div>
        </Card>
        <Card className="!p-0">
          <div className="text-slate-400">MTTD / MTTR</div>
          <div className="text-lg font-bold">{daily?.mttr_mttd?.mttd_minutes ?? 0}m / {daily?.mttr_mttd?.mttr_minutes ?? 0}m</div>
        </Card>
        <Card className="!p-0">
          <div className="text-slate-400">Total AI Cost</div>
          <div className="text-lg font-bold text-cyan-400">${daily?.summary?.ai_estimated_cost_usd ?? 0}</div>
        </Card>
      </div>

      <Card title="Data Quality Report History">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
              <tr>
                <th className="py-2 pr-3">Job</th>
                <th className="py-2 pr-3">Completeness</th>
                <th className="py-2 pr-3">Validity</th>
                <th className="py-2 pr-3">Uniqueness</th>
                <th className="py-2 pr-3">Orig → Final</th>
                <th className="py-2">Threshold</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {(dq?.items || []).map((r: any) => (
                <tr key={r.job_id}>
                  <td className="py-2 pr-3 font-medium">{r.job_name}</td>
                  <td className="py-2 pr-3">{r.completeness_score}%</td>
                  <td className="py-2 pr-3">{r.validity_score}%</td>
                  <td className="py-2 pr-3">{r.uniqueness_score}%</td>
                  <td className="py-2 pr-3">{r.overall_original_score}% → <strong>{r.overall_final_score}%</strong></td>
                  <td className="py-2"><StatusBadge status={r.passed_threshold ? 'Healthy' : 'Warning'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="AI Usage & Cost Metrics">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
              <tr>
                <th className="py-2 pr-3">Date</th>
                <th className="py-2 pr-3">Provider</th>
                <th className="py-2 pr-3">Requests</th>
                <th className="py-2 pr-3">Cache Hits</th>
                <th className="py-2 pr-3">Tokens</th>
                <th className="py-2">Est. Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {(ai?.items || []).map((a: any, idx: number) => (
                <tr key={idx}>
                  <td className="py-2 pr-3">{a.usage_date}</td>
                  <td className="py-2 pr-3 font-mono">{a.provider_name}</td>
                  <td className="py-2 pr-3">{a.request_count}</td>
                  <td className="py-2 pr-3 text-emerald-400">{a.cache_hit_count}</td>
                  <td className="py-2 pr-3">{a.total_tokens}</td>
                  <td className="py-2">${a.estimated_cost_usd.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

export function AdminPage({ section }: { section: 'ai' | 'notifications' | 'users' | 'audit' | 'settings' | 'health' }) {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)

  const [aiForm, setAiForm] = useState({
    provider_name: 'openai',
    display_name: '',
    model_identifier: '',
    base_url: '',
    api_key: '',
    is_default: true,
  })
  const [userForm, setUserForm] = useState({ username: '', email: '', full_name: '', password: '', role: 'Data Analyst' })
  const [notifForm, setNotifForm] = useState({ channel: 'slack', name: '', min_severity: 'High', recipients: '', endpoint_secret: '' })

  const { data: aiData } = useQuery({ queryKey: ['ai-providers'], queryFn: () => apiRequest('/admin/ai-providers'), enabled: section === 'ai' })
  const { data: notifData } = useQuery({ queryKey: ['notifications'], queryFn: () => apiRequest('/admin/notifications'), enabled: section === 'notifications' })
  const { data: usersData } = useQuery({ queryKey: ['users'], queryFn: () => apiRequest('/admin/users'), enabled: section === 'users' })
  const { data: auditData } = useQuery({ queryKey: ['audit-logs'], queryFn: () => apiRequest('/admin/audit-logs?limit=100'), enabled: section === 'audit' })
  const { data: settingsData } = useQuery({ queryKey: ['settings'], queryFn: () => apiRequest('/admin/settings'), enabled: section === 'settings' })
  const { data: healthData } = useQuery({ queryKey: ['sys-health'], queryFn: () => apiRequest('/admin/system-health'), enabled: section === 'health' })

  const addAiMut = useMutation({
    mutationFn: () => apiRequest('/admin/ai-providers', { method: 'POST', body: JSON.stringify(aiForm) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ai-providers'] })
      pushToast({ title: 'AI Provider saved securely', variant: 'success' })
    },
    onError: (e: any) => pushToast({ title: 'Error', description: e.message, variant: 'error' }),
  })

  const addUserMut = useMutation({
    mutationFn: () =>
      apiRequest('/admin/users', {
        method: 'POST',
        body: JSON.stringify({
          username: userForm.username,
          email: userForm.email,
          full_name: userForm.full_name,
          password: userForm.password,
          roles: [userForm.role],
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      pushToast({ title: 'User created', variant: 'success' })
    },
    onError: (e: any) => pushToast({ title: 'Error', description: e.message, variant: 'error' }),
  })

  const addNotifMut = useMutation({
    mutationFn: () =>
      apiRequest('/admin/notifications', {
        method: 'POST',
        body: JSON.stringify({
          channel: notifForm.channel,
          name: notifForm.name,
          min_severity: notifForm.min_severity,
          recipients: notifForm.recipients.split(',').map((s) => s.trim()).filter(Boolean),
          endpoint_secret: notifForm.endpoint_secret || null,
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
      pushToast({ title: 'Notification channel configured', variant: 'success' })
    },
    onError: (e: any) => pushToast({ title: 'Error', description: e.message, variant: 'error' }),
  })

  const updateSettingMut = useMutation({
    mutationFn: ({ key, val }: { key: string; val: string }) =>
      apiRequest(`/admin/settings/${encodeURIComponent(key)}`, { method: 'PUT', body: JSON.stringify({ setting_value: val }) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['settings'] })
      pushToast({ title: 'Setting updated', variant: 'success' })
    },
  })

  const submitAi = (e: React.FormEvent) => { e.preventDefault(); addAiMut.mutate() }
  const submitUser = (e: React.FormEvent) => { e.preventDefault(); addUserMut.mutate() }
  const submitNotif = (e: React.FormEvent) => { e.preventDefault(); addNotifMut.mutate() }

  return (
    <div className="space-y-6">
      {section === 'ai' && (
        <>
          <Card title="Configure AI Provider" subtitle="Credentials encrypted with Fernet at rest; zero hardcoded models or keys">
            <form onSubmit={submitAi} className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <select value={aiForm.provider_name} onChange={(e) => setAiForm({ ...aiForm, provider_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
                {['openai', 'anthropic', 'gemini', 'ollama', 'openai_compatible'].map((p) => (
                  <option key={p} value={p} className="bg-navy-900">{p}</option>
                ))}
              </select>
              <input required placeholder="Display Name" value={aiForm.display_name} onChange={(e) => setAiForm({ ...aiForm, display_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input required placeholder="Model Identifier" value={aiForm.model_identifier} onChange={(e) => setAiForm({ ...aiForm, model_identifier: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input placeholder="Base URL (optional / Ollama / OpenAI-compat)" value={aiForm.base_url} onChange={(e) => setAiForm({ ...aiForm, base_url: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input type="password" placeholder="API Key (stored encrypted)" value={aiForm.api_key} onChange={(e) => setAiForm({ ...aiForm, api_key: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Save Provider</Button>
            </form>
          </Card>
          <Card title="Configured AI Providers">
            <div className="space-y-2 text-xs">
              {(aiData?.items || []).map((p: any) => (
                <div key={p.provider_config_id} className="flex justify-between items-center rounded-lg border border-slate-800 p-3">
                  <div>
                    <div className="font-semibold">{p.display_name} ({p.provider_name})</div>
                    <div className="text-slate-400 font-mono">Model: {p.model_identifier} • Key: {p.api_key_masked || 'env/none'}</div>
                  </div>
                  <StatusBadge status={p.is_enabled ? 'Healthy' : 'Disabled'} />
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {section === 'notifications' && (
        <>
          <Card title="Add Notification Channel" subtitle="Email, Teams, Slack, Telegram, WhatsApp, or n8n webhook">
            <form onSubmit={submitNotif} className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <select value={notifForm.channel} onChange={(e) => setNotifForm({ ...notifForm, channel: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
                {['slack', 'teams', 'telegram', 'email', 'whatsapp', 'n8n'].map((c) => <option key={c} value={c} className="bg-navy-900">{c}</option>)}
              </select>
              <input required placeholder="Channel Name" value={notifForm.name} onChange={(e) => setNotifForm({ ...notifForm, name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <select value={notifForm.min_severity} onChange={(e) => setNotifForm({ ...notifForm, min_severity: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
                {['Information', 'Low', 'Medium', 'High', 'Critical'].map((s) => <option key={s} value={s} className="bg-navy-900">{s}</option>)}
              </select>
              <input placeholder="Recipients (comma-separated)" value={notifForm.recipients} onChange={(e) => setNotifForm({ ...notifForm, recipients: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input type="password" placeholder="Webhook URL / Bot Token" value={notifForm.endpoint_secret} onChange={(e) => setNotifForm({ ...notifForm, endpoint_secret: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <Button type="submit" size="sm">Save Channel</Button>
            </form>
          </Card>
          <Card title="Delivery History">
            <div className="space-y-2 text-xs">
              {(notifData?.history || []).map((h: any) => (
                <div key={h.notification_id} className="flex justify-between border-b border-slate-800 pb-2">
                  <span>[{h.channel}] {h.subject}</span>
                  <StatusBadge status={h.delivery_status} />
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {section === 'users' && (
        <>
          <Card title="Create User">
            <form onSubmit={submitUser} className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <input required placeholder="Username" value={userForm.username} onChange={(e) => setUserForm({ ...userForm, username: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input required placeholder="Email" value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input required placeholder="Full Name" value={userForm.full_name} onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input required type="password" placeholder="Password" value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <select value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
                {['Super Administrator', 'Administrator', 'Developer', 'Data Analyst', 'Operations User', 'Reviewer', 'Read-only User'].map((r) => (
                  <option key={r} value={r} className="bg-navy-900">{r}</option>
                ))}
              </select>
              <Button type="submit" size="sm">Create User</Button>
            </form>
          </Card>
          <Card title="Registered Users & RBAC Roles">
            <div className="space-y-2 text-xs">
              {(usersData?.items || []).map((u: any) => (
                <div key={u.user_id} className="flex justify-between border-b border-slate-800 pb-2">
                  <div><strong>{u.username}</strong> ({u.full_name}) — {u.email}</div>
                  <div className="flex gap-2">{u.roles.map((r: string) => <StatusBadge key={r} status={r} />)}</div>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      {section === 'audit' && (
        <Card title="Immutable Audit Trail" subtitle="All authentication, rule, review, scraper, and configuration actions">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">User</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Resource</th>
                  <th className="py-2">Correlation ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {(auditData?.items || []).map((a: any) => (
                  <tr key={a.audit_id}>
                    <td className="py-2 pr-3">{formatLocalTime(a.created_at)}</td>
                    <td className="py-2 pr-3">{a.username || 'system'}</td>
                    <td className="py-2 pr-3 font-mono text-cyan-400">{a.action}</td>
                    <td className="py-2 pr-3">{a.resource_type} ({a.resource_id || '-'})</td>
                    <td className="py-2 font-mono text-[11px]">{a.correlation_id || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {section === 'settings' && (
        <Card title="System Settings">
          <div className="space-y-2.5 text-xs">
            {(settingsData?.items || []).map((s: any) => (
              <div key={s.setting_key} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                <div>
                  <div className="font-mono font-semibold">{s.setting_key}</div>
                  <div className="text-slate-400">{s.description}</div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-cyan-400">{s.setting_value}</span>
                  {(s.setting_value === 'true' || s.setting_value === 'false') && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => updateSettingMut.mutate({ key: s.setting_key, val: s.setting_value === 'true' ? 'false' : 'true' })}
                    >
                      Toggle
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {section === 'health' && (
        <Card title="Host & Platform Health">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div className="rounded-lg border border-slate-800 p-4">
              <div className="text-slate-400">CPU Utilization</div>
              <div className="text-2xl font-bold text-cyan-400">{healthData?.cpu_percent ?? 0}%</div>
            </div>
            <div className="rounded-lg border border-slate-800 p-4">
              <div className="text-slate-400">Memory Utilization</div>
              <div className="text-2xl font-bold text-blue-400">{healthData?.memory_percent ?? 0}% ({healthData?.memory_used_mb ?? 0} MB)</div>
            </div>
            <div className="rounded-lg border border-slate-800 p-4">
              <div className="text-slate-400">Disk Utilization</div>
              <div className="text-2xl font-bold text-emerald-400">{healthData?.disk_percent ?? 0}%</div>
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
