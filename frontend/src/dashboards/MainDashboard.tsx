import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  Radar,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Card, Skeleton, StatusBadge, Button } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'

const PIE_COLORS = ['#10b981', '#06b6d4', '#f59e0b', '#ef4444', '#6366f1', '#64748b']

export function MainDashboard() {
  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ['dashboard'],
    queryFn: () => apiRequest('/reports/dashboard'),
    refetchInterval: 30_000,
  })

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      </div>
    )
  }

  const k = data?.kpis || {}

  const kpiCards = [
    { label: 'Active / Total Agents', value: `${k.active_agents ?? 0} / ${k.total_agents ?? 0}`, icon: Bot, badge: 'from-cyan-500 to-blue-600 shadow-cyan-500/25' },
    { label: 'Scrapers Healthy / Run', value: `${k.healthy_scrapers ?? 0} / ${k.running_scrapers ?? 0}`, icon: Radar, badge: 'from-emerald-500 to-teal-600 shadow-emerald-500/25' },
    { label: 'Failed / Warning Scrapers', value: `${k.failed_scrapers ?? 0} / ${k.warning_scrapers ?? 0}`, icon: AlertTriangle, badge: 'from-rose-500 to-pink-600 shadow-rose-500/25' },
    { label: 'Processed / Corrected', value: `${(k.total_processed_records ?? 0).toLocaleString()} / ${(k.corrected_records ?? 0).toLocaleString()}`, icon: Sparkles, badge: 'from-violet-500 to-purple-600 shadow-violet-500/25' },
    { label: 'Data Quality Score', value: `${k.overall_quality_score ?? 0}%`, icon: CheckCircle2, badge: 'from-emerald-500 to-green-600 shadow-emerald-500/25' },
    { label: 'Open / Critical Incidents', value: `${k.open_incidents ?? 0} / ${k.critical_incidents ?? 0}`, icon: ShieldAlert, badge: 'from-amber-500 to-orange-600 shadow-amber-500/25' },
    { label: 'Pending Review / Rejected', value: `${k.pending_review_records ?? 0} / ${k.rejected_records ?? 0}`, icon: Database, badge: 'from-orange-500 to-rose-500 shadow-orange-500/25' },
    { label: 'Successful Recoveries', value: `${k.successful_recoveries ?? 0}`, icon: RefreshCw, badge: 'from-sky-500 to-cyan-600 shadow-sky-500/25' },
    { label: 'AI Requests / Tokens', value: `${k.ai_requests ?? 0} / ${(k.ai_tokens ?? 0).toLocaleString()}`, icon: Cpu, badge: 'from-indigo-500 to-violet-600 shadow-indigo-500/25' },
    { label: 'Est. AI Cost (USD)', value: `$${(k.ai_estimated_cost_usd ?? 0).toFixed(4)}`, icon: Cpu, badge: 'from-fuchsia-500 to-pink-600 shadow-fuchsia-500/25' },
  ]

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight bg-gradient-to-r from-slate-900 via-blue-700 to-cyan-600 dark:from-white dark:via-cyan-200 dark:to-blue-400 bg-clip-text text-transparent">
            Operations Command Center
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Real-time metrics backed by SQL database records across Data Cleaning & Scraper Monitoring agents.
          </p>
        </div>
        <Button variant="primary" size="sm" onClick={() => refetch()} disabled={isFetching}>
          <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : 'group-hover:rotate-180 transition-transform duration-500'}`} />
          Refresh Telemetry
        </Button>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {kpiCards.map((c) => {
          const Icon = c.icon
          return (
            <Card key={c.label} className="group !p-0 hover:-translate-y-0.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">{c.label}</p>
                  <p className="mt-1.5 text-lg font-bold tracking-tight">{c.value}</p>
                </div>
                <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br ${c.badge} text-white shadow-md transition-transform duration-200 group-hover:scale-110 group-hover:-rotate-6`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
            </Card>
          )
        })}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card title="Data Quality Score Trend" subtitle="Original vs Final Quality Score per Cleaning Job">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.quality_trend || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="job_name" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1222', borderColor: '#1e293b', fontSize: 12 }} />
                <Area type="monotone" dataKey="original_score" name="Original %" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.15} />
                <Area type="monotone" dataKey="final_score" name="Final %" stroke="#06b6d4" fill="#06b6d4" fillOpacity={0.25} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Scraper Status & Error Distribution" subtitle="Live scraper states and incident categories">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data?.scraper_status_distribution || []} dataKey="count" nameKey="status" innerRadius={40} outerRadius={75} paddingAngle={3}>
                  {(data?.scraper_status_distribution || []).map((_: any, idx: number) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: '#0b1222', borderColor: '#1e293b', fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.error_category_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="category" tick={{ fontSize: 10, fill: '#94a3b8' }} />
                <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1222', borderColor: '#1e293b', fontSize: 12 }} />
                <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Agent Health & Recent Executions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card title="Registered AI Agents" subtitle="Live agent health and operational status">
          <div className="space-y-3">
            {(data?.agents || []).map((a: any) => (
              <div key={a.agent_id} className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 p-3">
                <div>
                  <div className="text-sm font-semibold">{a.agent_name}</div>
                  <div className="text-xs text-slate-500 font-mono">{a.agent_id}</div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={a.execution_status} />
                  <StatusBadge status={a.health_status} />
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card title="Recent Agent Activity" subtitle="Latest automated and manual executions">
          <div className="space-y-2.5 max-h-64 overflow-y-auto">
            {(data?.recent_activities || []).length === 0 ? (
              <p className="text-xs text-slate-500">No agent executions recorded yet.</p>
            ) : (
              (data?.recent_activities || []).map((act: any) => (
                <div key={act.execution_id} className="flex items-center justify-between text-xs border-b border-slate-100 dark:border-slate-800 pb-2">
                  <div>
                    <span className="font-semibold">{act.agent_id}</span>
                    <span className="ml-2 text-slate-500">({act.trigger_mode})</span>
                    <div className="text-[11px] text-slate-400">{formatLocalTime(act.started_at)}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-slate-400">{act.duration_ms ? `${act.duration_ms}ms` : '—'}</span>
                    <StatusBadge status={act.status} />
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}
