import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, CheckCheck, Edit3, Plus, X } from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest } from '@/services/api'
import { useAppStore } from '@/stores/appStore'

export function ReviewQueuePage({ initialSection = 'reviews' }: { initialSection?: 'reviews' | 'duplicates' | 'dictionary' }) {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)
  const [section, setSection] = useState(initialSection)

  useEffect(() => {
    setSection(initialSection)
  }, [initialSection])

  const [dictForm, setDictForm] = useState({ column_name: '', original_pattern: '', approved_replacement: '' })
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editValue, setEditValue] = useState('')
  const [addToDict, setAddToDict] = useState(true)
  const [applySimilar, setApplySimilar] = useState(true)
  const [selectedJobId, setSelectedJobId] = useState<string>('')

  const { data: reviewsData } = useQuery({
    queryKey: ['reviews'],
    queryFn: () => apiRequest('/reviews?status_filter=Pending&page_size=50'),
  })

  const { data: jobsData } = useQuery({
    queryKey: ['cleaning-jobs-mini'],
    queryFn: () => apiRequest('/cleaning/jobs?page_size=20'),
  })

  const { data: duplicatesData } = useQuery({
    queryKey: ['duplicates', selectedJobId],
    queryFn: () => apiRequest(`/cleaning/jobs/${selectedJobId}/duplicates`),
    enabled: !!selectedJobId && section === 'duplicates',
  })

  const { data: dictData } = useQuery({
    queryKey: ['dictionary'],
    queryFn: () => apiRequest('/cleaning/dictionary'),
    enabled: section === 'dictionary',
  })

  const approveMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/reviews/${id}/approve`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['reviews'] })
      pushToast({ title: 'Correction approved', variant: 'success' })
    },
  })

  const rejectMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/reviews/${id}/reject`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['reviews'] })
      pushToast({ title: 'Correction rejected', variant: 'info' })
    },
  })

  const editMut = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/reviews/${id}/edit`, {
        method: 'POST',
        body: JSON.stringify({ approved_value: editValue, add_to_dictionary: addToDict, apply_to_similar: applySimilar }),
      }),
    onSuccess: (res) => {
      setEditingId(null)
      queryClient.invalidateQueries({ queryKey: ['reviews'] })
      queryClient.invalidateQueries({ queryKey: ['dictionary'] })
      pushToast({
        title: 'Edited & approved',
        description: res.similar_updated ? `Also applied to ${res.similar_updated} similar records` : undefined,
        variant: 'success',
      })
    },
  })

  const bulkApproveMut = useMutation({
    mutationFn: () => apiRequest('/reviews/bulk-approve', { method: 'POST', body: JSON.stringify({ review_ids: selectedIds }) }),
    onSuccess: (res) => {
      setSelectedIds([])
      queryClient.invalidateQueries({ queryKey: ['reviews'] })
      pushToast({
        title: `Approved ${res.approved} items`,
        description: res.blocked_critical ? `${res.blocked_critical} critical items skipped` : undefined,
        variant: 'success',
      })
    },
  })

  const addDictMut = useMutation({
    mutationFn: () =>
      apiRequest('/cleaning/dictionary', {
        method: 'POST',
        body: JSON.stringify({
          column_name: dictForm.column_name || null,
          original_pattern: dictForm.original_pattern,
          approved_replacement: dictForm.approved_replacement,
        }),
      }),
    onSuccess: () => {
      setDictForm({ column_name: '', original_pattern: '', approved_replacement: '' })
      queryClient.invalidateQueries({ queryKey: ['dictionary'] })
      pushToast({ title: 'Added to correction dictionary', variant: 'success' })
    },
  })

  const items = reviewsData?.items || []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Human Review, Duplicates & Correction Dictionary</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Govern uncertain AI/rule corrections, review fuzzy duplicate clusters, and maintain approved mappings.
          </p>
        </div>
        <div className="flex gap-1.5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-navy-900/90 p-1">
          {([
            ['reviews', `Review Queue (${items.length})`, 'from-amber-500 to-orange-500'],
            ['duplicates', 'Duplicate Groups', 'from-pink-500 to-rose-500'],
            ['dictionary', 'Correction Dictionary', 'from-violet-500 to-indigo-500'],
          ] as const).map(([s, label, grad]) => (
            <button
              key={s}
              onClick={() => setSection(s)}
              className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all duration-200 ${section === s
                  ? `bg-gradient-to-r ${grad} text-white shadow-md scale-[1.02]`
                  : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800'
                }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {section === 'reviews' && (
        <Card
          title="Pending Human Review"
          action={
            selectedIds.length > 0 && (
              <Button size="sm" variant="success" onClick={() => bulkApproveMut.mutate()}>
                <CheckCheck className="h-3.5 w-3.5" /> Bulk Approve ({selectedIds.length})
              </Button>
            )
          }
        >
          {items.length === 0 ? (
            <EmptyState title="Review queue is empty" description="All uncertain corrections and flagged records have been resolved." />
          ) : (
            <div className="space-y-3">
              {items.map((r: any) => (
                <div key={r.review_id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(r.review_id)}
                        onChange={(e) =>
                          setSelectedIds((prev) =>
                            e.target.checked ? [...prev, r.review_id] : prev.filter((x) => x !== r.review_id),
                          )
                        }
                      />
                      <span className="font-semibold">Row #{r.row_index} • {r.column_name}</span>
                      <StatusBadge status={r.validation_status} />
                      {r.confidence_estimate != null && (
                        <span className="text-slate-400">Confidence: {(r.confidence_estimate * 100).toFixed(0)}%</span>
                      )}
                    </div>
                    <div className="flex gap-1.5">
                      <Button size="sm" variant="success" onClick={() => approveMut.mutate(r.review_id)}>
                        <Check className="h-3 w-3" /> Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setEditingId(r.review_id)
                          setEditValue(r.suggested_value || r.original_value || '')
                        }}
                      >
                        <Edit3 className="h-3 w-3" /> Edit
                      </Button>
                      <Button size="sm" variant="danger" onClick={() => rejectMut.mutate(r.review_id)}>
                        <X className="h-3 w-3" /> Reject
                      </Button>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-slate-100 dark:bg-navy-950 p-2.5 rounded">
                    <div>
                      <span className="text-slate-400">Original: </span>
                      <span className="font-mono">{r.original_value}</span>
                    </div>
                    <div>
                      <span className="text-cyan-400">Suggested: </span>
                      <span className="font-mono">{r.suggested_value}</span>
                    </div>
                  </div>
                  <p className="mt-1.5 text-slate-400">{r.explanation}</p>

                  {editingId === r.review_id && (
                    <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-800 pt-3">
                      <input
                        value={editValue}
                        onChange={(e) => setEditValue(e.target.value)}
                        className="flex-1 min-w-[200px] rounded border border-slate-700 bg-navy-950 px-2.5 py-1.5"
                      />
                      <label className="flex items-center gap-1.5">
                        <input type="checkbox" checked={applySimilar} onChange={(e) => setApplySimilar(e.target.checked)} />
                        Apply to similar
                      </label>
                      <label className="flex items-center gap-1.5">
                        <input type="checkbox" checked={addToDict} onChange={(e) => setAddToDict(e.target.checked)} />
                        Save to dictionary
                      </label>
                      <Button size="sm" onClick={() => editMut.mutate(r.review_id)}>Save & Approve</Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {section === 'duplicates' && (
        <Card
          title="Duplicate Detection Groups"
          subtitle="Fuzzy duplicates are grouped for human review and never auto-merged"
          action={
            <select
              value={selectedJobId}
              onChange={(e) => setSelectedJobId(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1 text-xs"
            >
              <option value="" className="bg-navy-900">Select Job...</option>
              {(jobsData?.items || []).map((j: any) => (
                <option key={j.job_id} value={j.job_id} className="bg-navy-900">{j.job_name}</option>
              ))}
            </select>
          }
        >
          {!selectedJobId ? (
            <EmptyState title="Select a cleaning job" description="Choose a processed cleaning job to inspect detected exact and fuzzy duplicate clusters." />
          ) : (duplicatesData?.items || []).length === 0 ? (
            <EmptyState title="No duplicates found" description="Zero exact or fuzzy duplicate groups were detected in this dataset." />
          ) : (
            <div className="space-y-4">
              {duplicatesData.items.map((g: any) => (
                <div key={g.group_id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                  <div className="flex justify-between mb-2">
                    <span className="font-semibold">Match: {g.match_type} ({g.similarity_score}% similarity)</span>
                    <StatusBadge status={g.resolution_status} />
                  </div>
                  <div className="space-y-1.5">
                    {g.records.map((rec: any) => (
                      <div key={rec.row_index} className="rounded bg-slate-100 dark:bg-navy-950 p-2 font-mono">
                        Row #{rec.row_index} {rec.is_primary ? '[Primary]' : '[Candidate]'}: {JSON.stringify(rec.data)}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {section === 'dictionary' && (
        <div className="space-y-6">
          <Card title="Add Dictionary Mapping">
            <form onSubmit={(e) => { e.preventDefault(); addDictMut.mutate() }} className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
              <input placeholder="Column (optional)" value={dictForm.column_name} onChange={(e) => setDictForm({ ...dictForm, column_name: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input required placeholder="Original Pattern" value={dictForm.original_pattern} onChange={(e) => setDictForm({ ...dictForm, original_pattern: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <input required placeholder="Approved Replacement" value={dictForm.approved_replacement} onChange={(e) => setDictForm({ ...dictForm, approved_replacement: e.target.value })} className="rounded-lg border border-slate-700 bg-transparent px-3 py-2" />
              <Button type="submit" size="sm"><Plus className="h-3.5 w-3.5" /> Add Mapping</Button>
            </form>
          </Card>
          <Card title="Reusable Correction Dictionary" subtitle="Approved mappings automatically applied to future cleaning runs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Column</th>
                    <th className="py-2 pr-3">Original Pattern</th>
                    <th className="py-2 pr-3">Approved Replacement</th>
                    <th className="py-2 pr-3">Usage Count</th>
                    <th className="py-2">Approved By</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {(dictData?.items || []).map((d: any) => (
                    <tr key={d.entry_id}>
                      <td className="py-2 pr-3 font-mono">{d.column_name || '*'}</td>
                      <td className="py-2 pr-3">{d.original_pattern}</td>
                      <td className="py-2 pr-3 text-cyan-400 font-medium">{d.approved_replacement}</td>
                      <td className="py-2 pr-3">{d.usage_count}</td>
                      <td className="py-2">{d.approved_by}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
