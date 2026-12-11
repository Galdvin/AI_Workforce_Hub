import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, HeartPulse, Play, Plus, RefreshCw, RotateCcw, Square, Terminal } from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'
import { useAppStore } from '@/stores/appStore'

export type ScraperView = 'overview' | 'registry' | 'live' | 'executions' | 'logs' | 'recovery'

export function ScraperMonitoringDashboard({ view = 'overview' }: { view?: ScraperView }) {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [selectedId, setSelectedId] = useState<string>('')
  const [logLevelFilter, setLogLevelFilter] = useState<string>('')
  const [form, setForm] = useState({
    scraper_name: '',
    technology: 'Python',
    target_source: '',
    executable_path: 'python',
    execution_path: '',
    output_file_path: '',
    log_file_path: '',
    output_format: 'csv',
    expected_min_records: 5,
    heartbeat_enabled: true,
    restart_allowed: false,
    auto_trigger_cleaning: true,
  })

  const { data: scrapersData } = useQuery({
    queryKey: ['scrapers', search, statusFilter],
    queryFn: () =>
      apiRequest(`/scrapers?${search ? `search=${encodeURIComponent(search)}&` : ''}${statusFilter ? `status_filter=${encodeURIComponent(statusFilter)}` : ''}`),
    refetchInterval: view === 'live' ? 5_000 : 15_000,
  })

  const scrapers = scrapersData?.items || []
  const effectiveScraperId = selectedId || scrapers[0]?.scraper_id || ''

  const { data: logsData } = useQuery({
    queryKey: ['scraper-logs', effectiveScraperId],
    queryFn: () => apiRequest(`/scrapers/${effectiveScraperId}/logs?limit=150`),
    enabled: !!effectiveScraperId && view === 'logs',
    refetchInterval: view === 'logs' ? 5_000 : false,
  })

  const { data: allExecsData } = useQuery({
    queryKey: ['scrapers-executions-all'],
    queryFn: () => apiRequest('/scrapers/executions/all?limit=100'),
    enabled: view === 'executions',
  })

  const { data: allRecoveryData } = useQuery({
    queryKey: ['scrapers-recovery-all'],
    queryFn: () => apiRequest('/scrapers/recovery/all?limit=100'),
    enabled: view === 'recovery',
  })

  const registerMut = useMutation({
    mutationFn: () => apiRequest('/scrapers', { method: 'POST', body: JSON.stringify(form) }),
    onSuccess: () => {
      setForm({ ...form, scraper_name: '', target_source: '', execution_path: '', output_file_path: '', log_file_path: '' })
      queryClient.invalidateQueries({ queryKey: ['scrapers'] })
      pushToast({ title: 'Scraper registered', variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Registration failed', description: err.message, variant: 'error' }),
  })

  const actionMut = useMutation({
    mutationFn: ({ id, op }: { id: string; op: 'start' | 'stop' | 'restart' | 'health' }) =>
      apiRequest(`/scrapers/${id}/${op}`, { method: op === 'health' ? 'GET' : 'POST' }),
    onSuccess: (_res, vars) => {
      queryClient.invalidateQueries({ queryKey: ['scrapers'] })
      queryClient.invalidateQueries({ queryKey: ['scraper-logs', vars.id] })
      queryClient.invalidateQueries({ queryKey: ['scrapers-executions-all'] })
      pushToast({ title: `Scraper ${vars.op} executed`, variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Scraper action failed', description: err.message, variant: 'error' }),
  })

  if (view === 'registry') {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Scraper Registry</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Register and govern approved Perl, Python, Playwright, Selenium, Scrapy, PowerShell, and API extractors.
          </p>
        </div>

        <Card title="Register Approved Scraper" subtitle="Execution paths & arguments are strictly allowlisted">
          <form onSubmit={(e) => { e.preventDefault(); registerMut.mutate() }} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <input required placeholder="Scraper Name" value={form.scraper_name} onChange={(e) => setForm({ ...form, scraper_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <select value={form.technology} onChange={(e) => setForm({ ...form, technology: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
              {['Python', 'Perl', 'Playwright', 'Selenium', 'Scrapy', 'Node.js', 'PowerShell', 'REST API'].map((t) => (
                <option key={t} value={t} className="bg-navy-900">{t}</option>
              ))}
            </select>
            <input placeholder="Target Website / Source" value={form.target_source} onChange={(e) => setForm({ ...form, target_source: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <input placeholder="Executable (e.g. python, perl)" value={form.executable_path} onChange={(e) => setForm({ ...form, executable_path: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <input placeholder="Script / Execution Path" value={form.execution_path} onChange={(e) => setForm({ ...form, execution_path: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <input placeholder="Output File Path" value={form.output_file_path} onChange={(e) => setForm({ ...form, output_file_path: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <input placeholder="Log File Path" value={form.log_file_path} onChange={(e) => setForm({ ...form, log_file_path: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <div className="flex items-center gap-4">
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.heartbeat_enabled} onChange={(e) => setForm({ ...form, heartbeat_enabled: e.target.checked })} /> Heartbeat</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.restart_allowed} onChange={(e) => setForm({ ...form, restart_allowed: e.target.checked })} /> Allow Restart</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.auto_trigger_cleaning} onChange={(e) => setForm({ ...form, auto_trigger_cleaning: e.target.checked })} /> Auto-Clean</label>
            </div>
            <Button type="submit" size="sm" disabled={registerMut.isPending}><Plus className="h-3.5 w-3.5" /> Register Scraper</Button>
          </form>
        </Card>

        <Card title={`Registered Scrapers (${scrapers.length})`}>
          {scrapers.length === 0 ? (
            <EmptyState title="No scrapers registered" description="Register a scraper above to start monitoring." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Tech</th>
                    <th className="py-2 pr-3">Server</th>
                    <th className="py-2 pr-3">Min Records</th>
                    <th className="py-2 pr-3">Retry Limit</th>
                    <th className="py-2 pr-3">Auto Restart</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {scrapers.map((s: any) => (
                    <tr key={s.scraper_id}>
                      <td className="py-2 pr-3 font-semibold">{s.scraper_name}</td>
                      <td className="py-2 pr-3 font-mono">{s.technology}</td>
                      <td className="py-2 pr-3">{s.server_name}</td>
                      <td className="py-2 pr-3">{s.expected_min_records}</td>
                      <td className="py-2 pr-3">{s.retry_limit}</td>
                      <td className="py-2 pr-3">{s.restart_allowed ? 'Allowed' : 'Disabled'}</td>
                      <td className="py-2"><StatusBadge status={s.current_status} /></td>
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

  if (view === 'live') {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold">Live Scraper Telemetry</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">Auto-refreshing every 5 seconds with live heartbeat, CPU/Memory, and health checks.</p>
          </div>
          <Button size="sm" variant="secondary" onClick={() => queryClient.invalidateQueries({ queryKey: ['scrapers'] })}>
            <RefreshCw className="h-3.5 w-3.5" /> Poll Now
          </Button>
        </div>

        {scrapers.length === 0 ? (
          <EmptyState icon={<HeartPulse className="h-9 w-9" />} title="No active scrapers" description="Register a scraper in Scraper Registry to observe live heartbeats and resource utilization." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {scrapers.map((s: any) => (
              <Card
                key={s.scraper_id}
                title={s.scraper_name}
                subtitle={`${s.technology} • ${s.server_name}`}
                action={<StatusBadge status={s.current_status} />}
              >
                <div className="grid grid-cols-2 gap-2 text-xs mb-4">
                  <div className="rounded bg-slate-100 dark:bg-navy-950 p-2"><span className="text-slate-400 block">Processed</span><strong>{s.processed_records}</strong></div>
                  <div className="rounded bg-slate-100 dark:bg-navy-950 p-2"><span className="text-slate-400 block">CPU / Mem</span><strong>{s.cpu_percent?.toFixed(1)}% / {s.memory_mb?.toFixed(0)}MB</strong></div>
                  <div className="rounded bg-slate-100 dark:bg-navy-950 p-2"><span className="text-slate-400 block">Success Rate</span><strong>{s.success_rate}%</strong></div>
                  <div className="rounded bg-slate-100 dark:bg-navy-950 p-2"><span className="text-slate-400 block">Last Heartbeat</span><strong>{formatLocalTime(s.last_heartbeat_at)}</strong></div>
                </div>
                <div className="flex gap-1.5">
                  <Button size="sm" variant="secondary" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'health' })}><Activity className="h-3 w-3" /> Check</Button>
                  <Button size="sm" variant="success" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'start' })}><Play className="h-3 w-3" /> Start</Button>
                  <Button size="sm" variant="danger" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'stop' })}><Square className="h-3 w-3" /> Stop</Button>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    )
  }

  if (view === 'executions') {
    const execs = allExecsData?.items || []
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Scraper Execution History</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">Cross-scraper execution runs, record yields, durations, and error categories.</p>
        </div>
        <Card title={`Executions (${execs.length})`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Scraper</th>
                  <th className="py-2 pr-3">Trigger</th>
                  <th className="py-2 pr-3">PID</th>
                  <th className="py-2 pr-3">Records (OK / Fail)</th>
                  <th className="py-2 pr-3">Duration</th>
                  <th className="py-2 pr-3">Started</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {execs.map((e: any) => (
                  <tr key={e.execution_id}>
                    <td className="py-2 pr-3 font-semibold">{e.scraper_name}</td>
                    <td className="py-2 pr-3 font-mono">{e.trigger_type}</td>
                    <td className="py-2 pr-3">{e.process_id || '—'}</td>
                    <td className="py-2 pr-3">{e.processed_records} ({e.success_count} / {e.failure_count})</td>
                    <td className="py-2 pr-3">{e.duration_seconds != null ? `${e.duration_seconds}s` : '—'}</td>
                    <td className="py-2 pr-3">{formatLocalTime(e.started_at)}</td>
                    <td className="py-2"><StatusBadge status={e.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    )
  }

  if (view === 'logs') {
    const logs = (logsData?.items || []).filter((l: any) => !logLevelFilter || l.level === logLevelFilter)
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold">Live Scraper Logs</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">Sanitized operational logs and file tails per scraper.</p>
          </div>
          <div className="flex gap-2 text-xs">
            <select value={effectiveScraperId} onChange={(e) => setSelectedId(e.target.value)} className="rounded-lg border border-slate-700 bg-navy-900 px-3 py-1.5">
              {scrapers.map((s: any) => <option key={s.scraper_id} value={s.scraper_id}>{s.scraper_name}</option>)}
            </select>
            <select value={logLevelFilter} onChange={(e) => setLogLevelFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-navy-900 px-3 py-1.5">
              <option value="">All Levels</option>
              <option value="ERROR">ERROR</option>
              <option value="WARNING">WARNING</option>
              <option value="INFO">INFO</option>
              <option value="FILE">FILE</option>
            </select>
          </div>
        </div>
        <Card title="Log Stream" action={<Terminal className="h-4 w-4 text-cyan-400" />}>
          <div className="max-h-[480px] overflow-y-auto rounded-lg bg-navy-950 p-4 font-mono text-xs space-y-1.5">
            {logs.length === 0 ? (
              <div className="text-slate-500">No log entries found for the selected scraper.</div>
            ) : (
              logs.map((l: any, i: number) => (
                <div key={i} className={l.level === 'ERROR' ? 'text-rose-400' : l.level === 'WARNING' ? 'text-amber-300' : 'text-slate-300'}>
                  <span className="text-slate-500 mr-2">[{l.source}]</span>
                  <strong>[{l.level}]</strong> {l.message}
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    )
  }

  if (view === 'recovery') {
    const attempts = allRecoveryData?.items || []
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Recovery History & Policy Matrix</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">Controlled backoff retries, circuit breaker actions, and policy enforcement log.</p>
        </div>
        <Card title={`Recovery Attempts (${attempts.length})`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Scraper</th>
                  <th className="py-2 pr-3">Policy Action</th>
                  <th className="py-2 pr-3">Attempt #</th>
                  <th className="py-2 pr-3">Delay</th>
                  <th className="py-2 pr-3">Outcome</th>
                  <th className="py-2 pr-3">Notes</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {attempts.map((a: any) => (
                  <tr key={a.attempt_id}>
                    <td className="py-2 pr-3 font-semibold">{a.scraper_name}</td>
                    <td className="py-2 pr-3 font-mono">{a.policy_action}</td>
                    <td className="py-2 pr-3">#{a.attempt_number}</td>
                    <td className="py-2 pr-3">{a.delay_seconds}s</td>
                    <td className="py-2 pr-3"><StatusBadge status={a.outcome} /></td>
                    <td className="py-2 pr-3 max-w-xs truncate">{a.notes}</td>
                    <td className="py-2">{formatLocalTime(a.attempted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    )
  }

  // view === 'overview' (/scrapers)
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Scraper Monitoring Command Center</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">Overview, search, status filtering, and approved scraper controls.</p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => queryClient.invalidateQueries({ queryKey: ['scrapers'] })}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      </div>

      <div className="flex flex-wrap gap-3 text-xs">
        <input placeholder="Search scrapers..." value={search} onChange={(e) => setSearch(e.target.value)} className="w-64 rounded-lg border border-slate-700 bg-white dark:bg-navy-900 px-3 py-1.5" />
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-700 bg-white dark:bg-navy-900 px-3 py-1.5">
          <option value="">All Statuses</option>
          {['Healthy', 'Running', 'Scheduled', 'Warning', 'Failed', 'Stalled', 'Authentication Required', 'Access Restricted', 'Recovering', 'Paused', 'Disabled'].map((st) => (
            <option key={st} value={st}>{st}</option>
          ))}
        </select>
      </div>

      <Card title={`Monitored Scrapers (${scrapers.length})`}>
        {scrapers.length === 0 ? (
          <EmptyState title="No scrapers registered" description="Go to Scraper Registry to register your first scraper." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Scraper</th>
                  <th className="py-2 pr-3">Tech</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Last Heartbeat</th>
                  <th className="py-2 pr-3">Records</th>
                  <th className="py-2 pr-3">Success %</th>
                  <th className="py-2 pr-3">Incidents</th>
                  <th className="py-2">Controls</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {scrapers.map((s: any) => (
                  <tr key={s.scraper_id}>
                    <td className="py-2.5 pr-3 font-semibold">{s.scraper_name}</td>
                    <td className="py-2.5 pr-3 font-mono">{s.technology}</td>
                    <td className="py-2.5 pr-3"><StatusBadge status={s.current_status} /></td>
                    <td className="py-2.5 pr-3">{formatLocalTime(s.last_heartbeat_at)}</td>
                    <td className="py-2.5 pr-3">{s.processed_records} / min {s.expected_min_records}</td>
                    <td className="py-2.5 pr-3">{s.success_rate}%</td>
                    <td className="py-2.5 pr-3">{s.open_incidents}</td>
                    <td className="py-2.5 flex gap-1">
                      <Button size="sm" variant="secondary" title="Check Health" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'health' })}><Activity className="h-3 w-3" /></Button>
                      <Button size="sm" variant="success" title="Start" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'start' })}><Play className="h-3 w-3" /></Button>
                      <Button size="sm" variant="danger" title="Stop" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'stop' })}><Square className="h-3 w-3" /></Button>
                      {s.restart_allowed && (
                        <Button size="sm" variant="secondary" title="Restart" onClick={() => actionMut.mutate({ id: s.scraper_id, op: 'restart' })}><RotateCcw className="h-3 w-3" /></Button>
                      )}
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
