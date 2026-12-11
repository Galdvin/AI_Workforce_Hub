import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Activity, RefreshCw } from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'

export function ActivityTimelinePage() {
  const [kindFilter, setKindFilter] = useState<'all' | 'agent_execution' | 'agent_event' | 'audit'>('all')

  const { data, isFetching, refetch } = useQuery({
    queryKey: ['activity-timeline'],
    queryFn: () => apiRequest('/reports/timeline?limit=100'),
    refetchInterval: 20_000,
  })

  const items = (data?.items || []).filter((it: any) => kindFilter === 'all' || it.kind === kindFilter)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Unified Activity Timeline</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Chronological stream of agent executions, cross-agent events, and user audit actions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-1 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-navy-900/90 p-1">
            {([
              ['all', 'All Events', 'from-cyan-500 to-blue-500'],
              ['agent_execution', 'Agent Executions', 'from-violet-500 to-fuchsia-500'],
              ['agent_event', 'Agent Events', 'from-emerald-500 to-teal-500'],
              ['audit', 'Audit Actions', 'from-amber-500 to-orange-500'],
            ] as const).map(([key, label, grad]) => (
              <button
                key={key}
                onClick={() => setKindFilter(key)}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-all duration-200 ${
                  kindFilter === key
                    ? `bg-gradient-to-r ${grad} text-white shadow-md scale-[1.02]`
                    : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <Button size="sm" variant="secondary" onClick={() => refetch()} disabled={isFetching}>
            <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : 'group-hover:rotate-180 transition-transform duration-500'}`} />
          </Button>
        </div>
      </div>

      <Card title={`Activity Feed (${items.length})`} subtitle="Sorted newest first (Asia/Kolkata display)">
        {items.length === 0 ? (
          <EmptyState icon={<Activity className="h-8 w-8" />} title="No activity recorded" description="Run a cleaning job, scraper scan, or configuration update to populate the timeline." />
        ) : (
          <div className="space-y-3">
            {items.map((it: any) => (
              <div key={`${it.kind}-${it.id}`} className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-200 dark:bg-navy-800 px-2 py-0.5 font-mono text-[10px] uppercase text-cyan-400">
                      {it.kind.replace('_', ' ')}
                    </span>
                    <span className="font-semibold">{it.title}</span>
                  </div>
                  <div className="text-slate-500 dark:text-slate-400">
                    Actor: <span className="text-slate-300">{it.actor}</span> • {it.details}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-[11px] text-slate-400">{formatLocalTime(it.timestamp)}</span>
                  <StatusBadge status={it.status} />
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}
