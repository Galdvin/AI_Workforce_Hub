import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Database, Play, Plus, ShieldCheck, Trash2 } from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest } from '@/services/api'
import { useAppStore } from '@/stores/appStore'

const RULE_TYPES = [
  'mandatory', 'min_length', 'max_length', 'data_type', 'regex', 'allowed_values',
  'prohibited_values', 'numeric_range', 'date_range', 'unique', 'composite_unique',
  'cross_column', 'conditional', 'referential', 'language', 'url', 'email', 'coordinate', 'business_rule',
]

export function ValidationRulesPage({ view = 'rules' }: { view?: 'sources' | 'rules' | 'templates' }) {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)

  const [form, setForm] = useState({
    rule_name: '',
    rule_group: 'Hotel Master',
    domain: 'Hotel',
    target_column: 'hotel_name',
    rule_type: 'mandatory',
    severity: 'Error',
    action: 'FlagReview',
    rule_config_str: '{}',
  })

  const [sourceForm, setSourceForm] = useState({
    source_name: '',
    source_type: 'sql_server',
    description: '',
    is_read_only: true,
    connection_url: '',
  })

  const { data: rulesData } = useQuery({
    queryKey: ['validation-rules'],
    queryFn: () => apiRequest('/validation/rules'),
    enabled: view === 'rules',
  })

  const { data: templatesData } = useQuery({
    queryKey: ['cleaning-templates'],
    queryFn: () => apiRequest('/cleaning/templates'),
    enabled: view === 'templates',
  })

  const { data: sourcesData } = useQuery({
    queryKey: ['data-sources'],
    queryFn: () => apiRequest('/cleaning/sources'),
    enabled: view === 'sources',
  })

  const createRuleMut = useMutation({
    mutationFn: () =>
      apiRequest('/validation/rules', {
        method: 'POST',
        body: JSON.stringify({
          rule_name: form.rule_name,
          rule_group: form.rule_group,
          domain: form.domain,
          target_column: form.target_column || null,
          rule_type: form.rule_type,
          severity: form.severity,
          action: form.action,
          rule_config: JSON.parse(form.rule_config_str || '{}'),
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['validation-rules'] })
      setForm({ ...form, rule_name: '' })
      pushToast({ title: 'Validation rule created', variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Failed to create rule', description: err.message, variant: 'error' }),
  })

  const deleteRuleMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/validation/rules/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['validation-rules'] })
      pushToast({ title: 'Rule deleted', variant: 'info' })
    },
  })

  const createSourceMut = useMutation({
    mutationFn: () =>
      apiRequest('/cleaning/sources', {
        method: 'POST',
        body: JSON.stringify({
          source_name: sourceForm.source_name,
          source_type: sourceForm.source_type,
          description: sourceForm.description,
          is_read_only: sourceForm.is_read_only,
          connection_config: sourceForm.source_type === 'rest_api' ? { url: sourceForm.connection_url } : { connection_url: sourceForm.connection_url },
        }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['data-sources'] })
      setSourceForm({ ...sourceForm, source_name: '', connection_url: '' })
      pushToast({ title: 'Data source registered', variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Failed to save source', description: err.message, variant: 'error' }),
  })

  const testSourceMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/cleaning/sources/${id}/test`, { method: 'POST' }),
    onSuccess: (res) => pushToast({ title: 'Connection test succeeded', description: res.message || `Rows: ${res.preview_rows}`, variant: 'success' }),
    onError: (err: any) => pushToast({ title: 'Connection test failed', description: err.message, variant: 'error' }),
  })

  if (view === 'sources') {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Data Sources & Connectors</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Register and test read-only SQL Server databases, SSRF-protected REST APIs, and folder connectors.
          </p>
        </div>

        <Card title="Register Data Source">
          <form onSubmit={(e) => { e.preventDefault(); createSourceMut.mutate() }} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <input required placeholder="Source Name" value={sourceForm.source_name} onChange={(e) => setSourceForm({ ...sourceForm, source_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
            <select value={sourceForm.source_type} onChange={(e) => setSourceForm({ ...sourceForm, source_type: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
              <option value="sql_server" className="bg-navy-900">Microsoft SQL Server</option>
              <option value="rest_api" className="bg-navy-900">REST API Endpoint</option>
              <option value="local_folder" className="bg-navy-900">Local / Network Folder</option>
            </select>
            <input placeholder="Connection URL / Endpoint / Folder Path" value={sourceForm.connection_url} onChange={(e) => setSourceForm({ ...sourceForm, connection_url: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2 lg:col-span-2" />
            <input placeholder="Description" value={sourceForm.description} onChange={(e) => setSourceForm({ ...sourceForm, description: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2 lg:col-span-2" />
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={sourceForm.is_read_only} onChange={(e) => setSourceForm({ ...sourceForm, is_read_only: e.target.checked })} />
              Enforce Read-Only Mode
            </label>
            <Button type="submit" size="sm" disabled={createSourceMut.isPending}><Plus className="h-3.5 w-3.5" /> Save Connector</Button>
          </form>
        </Card>

        <Card title="Configured Data Sources">
          {(sourcesData?.items || []).length === 0 ? (
            <EmptyState icon={<Database className="h-8 w-8" />} title="No external data sources registered" description="Add a SQL Server, REST API, or folder connector above, or upload datasets directly in New Cleaning Job." />
          ) : (
            <div className="space-y-2.5 text-xs">
              {sourcesData.items.map((s: any) => (
                <div key={s.data_source_id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 flex items-center justify-between">
                  <div>
                    <div className="font-semibold">{s.source_name}</div>
                    <div className="text-slate-400">{s.source_type} • {s.is_read_only ? 'Read-Only' : 'Read/Write'} • {s.description || '—'}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={s.is_active ? 'Healthy' : 'Disabled'} />
                    <Button size="sm" variant="secondary" onClick={() => testSourceMut.mutate(s.data_source_id)}>
                      <Play className="h-3 w-3" /> Test
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    )
  }

  if (view === 'templates') {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Cleaning Templates</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Reusable domain presets for Hotel & OTA datasets and general business data.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {(templatesData?.items || []).map((t: any) => (
            <Card key={t.template_id} title={t.template_name} subtitle={`Domain: ${t.domain} • ${t.is_built_in ? 'Built-in Template' : 'Custom'}`} action={<StatusBadge status={t.domain} />}>
              <p className="text-xs text-slate-400 mb-3">{t.description}</p>
              <div className="rounded-lg bg-slate-100 dark:bg-navy-950 p-3 text-xs font-mono">
                <div className="flex items-center gap-1.5 text-cyan-400 mb-1"><ShieldCheck className="h-3.5 w-3.5" /> Policy Configuration</div>
                <pre>{JSON.stringify(t.config, null, 2)}</pre>
              </div>
            </Card>
          ))}
        </div>
      </div>
    )
  }

  // view === 'rules'
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Validation Rules Engine</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Manage declarative, versioned data validation rules across 19 built-in rule types.
        </p>
      </div>

      <Card title="Create Validation Rule">
        <form onSubmit={(e) => { e.preventDefault(); createRuleMut.mutate() }} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <input required placeholder="Rule Name" value={form.rule_name} onChange={(e) => setForm({ ...form, rule_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
          <input placeholder="Target Column (e.g. price)" value={form.target_column} onChange={(e) => setForm({ ...form, target_column: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
          <select value={form.rule_type} onChange={(e) => setForm({ ...form, rule_type: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
            {RULE_TYPES.map((rt) => <option key={rt} value={rt} className="bg-navy-900">{rt}</option>)}
          </select>
          <select value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
            {['Information', 'Warning', 'Error', 'Critical'].map((s) => <option key={s} value={s} className="bg-navy-900">{s}</option>)}
          </select>
          <select value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2">
            {['Accept', 'AutoCorrect', 'FlagReview', 'Reject', 'Quarantine', 'NotifyAdmin', 'StopJob'].map((a) => <option key={a} value={a} className="bg-navy-900">{a}</option>)}
          </select>
          <input placeholder='Config JSON e.g. {"min":1}' value={form.rule_config_str} onChange={(e) => setForm({ ...form, rule_config_str: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2 font-mono sm:col-span-2" />
          <Button type="submit" size="sm" disabled={createRuleMut.isPending}><Plus className="h-3.5 w-3.5" /> Add Rule</Button>
        </form>
      </Card>

      <Card title={`Active Validation Rules (${rulesData?.items?.length || 0})`}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
              <tr>
                <th className="py-2 pr-3">Rule</th>
                <th className="py-2 pr-3">Domain</th>
                <th className="py-2 pr-3">Column</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Severity</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Ver</th>
                <th className="py-2">Delete</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {(rulesData?.items || []).map((r: any) => (
                <tr key={r.rule_id}>
                  <td className="py-2 pr-3 font-medium">{r.rule_name}</td>
                  <td className="py-2 pr-3">{r.domain}</td>
                  <td className="py-2 pr-3 font-mono">{r.target_column || '*'}</td>
                  <td className="py-2 pr-3 font-mono">{r.rule_type}</td>
                  <td className="py-2 pr-3"><StatusBadge status={r.severity} /></td>
                  <td className="py-2 pr-3">{r.action}</td>
                  <td className="py-2 pr-3">v{r.current_version}</td>
                  <td className="py-2">
                    <button onClick={() => deleteRuleMut.mutate(r.rule_id)} className="text-rose-400 hover:text-rose-300">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}
