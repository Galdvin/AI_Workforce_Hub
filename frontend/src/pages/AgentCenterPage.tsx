import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bot, Play, Activity } from 'lucide-react'
import { Button, Card, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'
import { useAppStore } from '@/stores/appStore'

export function AgentCenterPage() {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)
  const [selectedAgent, setSelectedAgent] = useState<string>('agent-scraper-monitoring')

  const { data: agentsData } = useQuery({
    queryKey: ['agents'],
    queryFn: () => apiRequest('/agents'),
  })

  const { data: execData } = useQuery({
    queryKey: ['agent-executions', selectedAgent],
    queryFn: () => apiRequest(`/agents/${selectedAgent}/executions`),
    enabled: !!selectedAgent,
  })

  const runMutation = useMutation({
    mutationFn: (agentId: string) =>
      apiRequest(`/agents/${agentId}/execute`, {
        method: 'POST',
        body: JSON.stringify({ trigger_mode: 'manual', payload: {} }),
      }),
    onSuccess: (res, agentId) => {
      pushToast({ title: `Executed ${agentId}`, description: `Status: ${res.status}`, variant: 'success' })
      queryClient.invalidateQueries({ queryKey: ['agents'] })
      queryClient.invalidateQueries({ queryKey: ['agent-executions', agentId] })
    },
    onError: (err: any) => pushToast({ title: 'Execution failed', description: err.message, variant: 'error' }),
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">AI Agent Center & Activity Timeline</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Centralized registry of autonomous agents, execution schemas, health status, and execution history.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {(agentsData?.items || []).map((a: any) => (
          <Card
            key={a.agent_id}
            title={a.agent_name}
            subtitle={`${a.agent_id} • v${a.version}`}
            action={<StatusBadge status={a.health_status} />}
          >
            <p className="text-xs text-slate-600 dark:text-slate-300 mb-4">{a.description}</p>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Bot className="h-4 w-4 text-cyan-400" />
                <span>State: {a.execution_status}</span>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => setSelectedAgent(a.agent_id)}>
                  <Activity className="h-3.5 w-3.5" /> View History
                </Button>
                {a.agent_id === 'agent-scraper-monitoring' && (
                  <Button size="sm" onClick={() => runMutation.mutate(a.agent_id)} disabled={runMutation.isPending}>
                    <Play className="h-3.5 w-3.5" /> Run Monitoring Scan
                  </Button>
                )}
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Card title={`Execution Timeline: ${selectedAgent}`} subtitle="Correlation IDs, resource usage, and AI token telemetry">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
              <tr>
                <th className="py-2 pr-4">Started</th>
                <th className="py-2 pr-4">Mode</th>
                <th className="py-2 pr-4">Triggered By</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">Duration</th>
                <th className="py-2 pr-4">AI Tokens / Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {(execData?.items || []).map((e: any) => (
                <tr key={e.execution_id}>
                  <td className="py-2.5 pr-4">{formatLocalTime(e.started_at)}</td>
                  <td className="py-2.5 pr-4 font-mono">{e.trigger_mode}</td>
                  <td className="py-2.5 pr-4">{e.triggered_by}</td>
                  <td className="py-2.5 pr-4"><StatusBadge status={e.status} /></td>
                  <td className="py-2.5 pr-4">{e.duration_ms ? `${e.duration_ms} ms` : '—'}</td>
                  <td className="py-2.5 pr-4">{e.ai_tokens_used} tok / ${e.ai_estimated_cost_usd.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
