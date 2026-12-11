import React, { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import {
  CheckCircle2,
  Download,
  FileBarChart2,
  FileSpreadsheet,
  Loader2,
  Play,
  RotateCcw,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
} from 'lucide-react'
import { Button, Card, EmptyState, StatusBadge } from '@/components/ui/Primitives'
import { apiRequest, formatLocalTime } from '@/services/api'
import { useAppStore, useWorkspaceStore } from '@/stores/appStore'

export type CleaningView = 'overview' | 'new' | 'profiling' | 'jobs' | 'quality'

export function DataCleaningDashboard({ view = 'overview' }: { view?: CleaningView }) {
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)

  const {
    uploadedInfo,
    selectedSheet,
    selectedColumns,
    domain,
    jobName,
    useAi,
    exportFormat,
    profileResult,
    activeJobId,
    setCleaningDraft,
    resetCleaningDraft,
  } = useWorkspaceStore()

  const [statusFilter, setStatusFilter] = useState<string>('')
  const [page, setPage] = useState(1)

  const { data: jobsData } = useQuery({
    queryKey: ['cleaning-jobs'],
    queryFn: () => apiRequest('/cleaning/jobs?page_size=50'),
    refetchInterval: (query) => {
      const items = (query.state.data as any)?.items || []
      const anyRunning = items.some((j: any) => j.status === 'Queued' || j.status === 'Running')
      return anyRunning ? 2000 : false
    },
  })

  const jobs = jobsData?.items || []
  const effectiveJobId = activeJobId || jobs[0]?.job_id || null

  const { data: jobDetail } = useQuery({
    queryKey: ['cleaning-job', effectiveJobId],
    queryFn: () => apiRequest(`/cleaning/jobs/${effectiveJobId}`),
    enabled: !!effectiveJobId,
    refetchInterval: (query) => {
      const st = (query.state.data as any)?.status
      return st === 'Queued' || st === 'Running' ? 1500 : false
    },
  })

  // Refresh job list & dashboard once active background job finishes
  useEffect(() => {
    if (jobDetail?.status === 'Completed' || jobDetail?.status === 'Failed' || jobDetail?.status === 'StoppedByRule') {
      queryClient.invalidateQueries({ queryKey: ['cleaning-jobs'] })
      queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    }
  }, [jobDetail?.status, queryClient])

  const { data: resultsData } = useQuery({
    queryKey: ['cleaning-results', effectiveJobId, page, statusFilter],
    queryFn: () =>
      apiRequest(
        `/cleaning/jobs/${effectiveJobId}/results?page=${page}&page_size=25${statusFilter ? `&status_filter=${statusFilter}` : ''}`,
      ),
    enabled: !!effectiveJobId && view === 'quality' && jobDetail?.status !== 'Running' && jobDetail?.status !== 'Queued',
  })

  const { data: qualityData } = useQuery({
    queryKey: ['cleaning-quality', effectiveJobId],
    queryFn: () => apiRequest(`/cleaning/jobs/${effectiveJobId}/quality`),
    enabled: !!effectiveJobId && view === 'quality' && jobDetail?.status !== 'Running' && jobDetail?.status !== 'Queued',
  })

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      return apiRequest('/cleaning/upload', { method: 'POST', body: fd })
    },
    onSuccess: (res) => {
      setCleaningDraft({
        uploadedInfo: res,
        selectedSheet: res.sheets?.[0] || '',
        selectedColumns: res.columns || [],
        jobName: `Clean_${res.original_name}`,
        profileResult: null,
        activeJobId: null,
      })
      pushToast({ title: 'Dataset uploaded', description: `${res.original_name} ready`, variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Upload failed', description: err.message, variant: 'error' }),
  })

  const profileMutation = useMutation({
    mutationFn: () =>
      apiRequest('/cleaning/profile', {
        method: 'POST',
        body: JSON.stringify({
          file_name: uploadedInfo.file_name,
          source_format: uploadedInfo.source_format,
          sheet_name: selectedSheet || null,
          selected_columns: selectedColumns,
        }),
      }),
    onSuccess: (res) => {
      setCleaningDraft({ profileResult: res })
      pushToast({ title: 'Data profiling complete', variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Profiling failed', description: err.message, variant: 'error' }),
  })

  const runJobMutation = useMutation({
    mutationFn: () =>
      apiRequest('/cleaning/jobs', {
        method: 'POST',
        body: JSON.stringify({
          job_name: jobName || `Clean_${uploadedInfo.original_name}`,
          file_name: uploadedInfo.file_name,
          source_format: uploadedInfo.source_format,
          domain,
          sheet_name: selectedSheet || null,
          selected_columns: selectedColumns,
          use_ai: useAi,
          export_format: exportFormat,
          run_async: true,
        }),
      }),
    onSuccess: (res) => {
      setCleaningDraft({ activeJobId: res.job_id })
      queryClient.invalidateQueries({ queryKey: ['cleaning-jobs'] })
      pushToast({
        title: 'Cleaning job started in background',
        description: 'You can switch tabs freely — progress is preserved.',
        variant: 'info',
      })
    },
    onError: (err: any) => pushToast({ title: 'Cleaning failed to start', description: err.message, variant: 'error' }),
  })

  const jobActionMut = useMutation({
    mutationFn: ({ id, op }: { id: string; op: 'cancel' | 'retry' }) =>
      apiRequest(`/cleaning/jobs/${id}/${op}`, { method: 'POST' }),
    onSuccess: (_res, vars) => {
      queryClient.invalidateQueries({ queryKey: ['cleaning-jobs'] })
      queryClient.invalidateQueries({ queryKey: ['cleaning-job', vars.id] })
      pushToast({ title: `Job ${vars.op} executed`, variant: 'success' })
    },
    onError: (err: any) => pushToast({ title: 'Action failed', description: err.message, variant: 'error' }),
  })

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    const file = e.dataTransfer.files?.[0]
    if (file) uploadMutation.mutate(file)
  }

  const handleDownload = async (fileName: string) => {
    if (!effectiveJobId) return
    const token = useAppStore.getState().token
    const resp = await fetch(`/api/v1/cleaning/jobs/${effectiveJobId}/export?file_name=${encodeURIComponent(fileName)}`, {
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

  const selectedJob = jobDetail || jobs.find((j: any) => j.job_id === effectiveJobId)
  const activeProfile = profileResult || jobDetail?.profiling
  const isActiveJobRunning =
    !!activeJobId && (selectedJob?.status === 'Queued' || selectedJob?.status === 'Running')
  const progressPct =
    selectedJob?.total_records > 0
      ? Math.min(100, Math.round(((selectedJob?.processed_records || 0) / selectedJob.total_records) * 100))
      : 0

  if (view === 'overview') {
    const totalProcessed = jobs.reduce((acc: number, j: any) => acc + (j.processed_records || 0), 0)
    const totalCorrected = jobs.reduce((acc: number, j: any) => acc + (j.corrected_records || 0), 0)
    const totalRejected = jobs.reduce((acc: number, j: any) => acc + (j.rejected_records || 0), 0)
    const scored = jobs.filter((j: any) => j.final_quality_score != null)
    const avgScore = scored.length
      ? (scored.reduce((acc: number, j: any) => acc + j.final_quality_score, 0) / scored.length).toFixed(2)
      : '0.00'

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold">Data Cleaning & Validation Agent</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Agent overview, aggregate throughput, quality improvements, and quick launch controls.
            </p>
          </div>
          <div className="flex gap-2">
            <Link to="/cleaning/new"><Button size="sm"><Upload className="h-3.5 w-3.5" /> New Cleaning Job</Button></Link>
            <Link to="/cleaning/reviews"><Button size="sm" variant="secondary">Review Queue</Button></Link>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <Card className="!p-0"><div className="text-[11px] text-slate-400">Total Jobs</div><div className="text-xl font-bold mt-1">{jobs.length}</div></Card>
          <Card className="!p-0"><div className="text-[11px] text-slate-400">Processed Records</div><div className="text-xl font-bold mt-1 text-cyan-400">{totalProcessed.toLocaleString()}</div></Card>
          <Card className="!p-0"><div className="text-[11px] text-slate-400">Corrected / Rejected</div><div className="text-xl font-bold mt-1">{totalCorrected} / <span className="text-rose-400">{totalRejected}</span></div></Card>
          <Card className="!p-0"><div className="text-[11px] text-slate-400">Average Final Quality</div><div className="text-xl font-bold mt-1 text-emerald-400">{avgScore}%</div></Card>
        </div>

        <Card title="Recent Cleaning Jobs" subtitle="Select any job from Processing Jobs or Quality Reports for detailed cell diffs">
          {jobs.length === 0 ? (
            <EmptyState
              icon={<Sparkles className="h-9 w-9" />}
              title="No cleaning jobs run yet"
              description="Start a new cleaning job to profile, clean, validate, and score a dataset."
              action={<Link to="/cleaning/new"><Button size="sm">Create First Job</Button></Link>}
            />
          ) : (
            <div className="space-y-2 text-xs">
              {jobs.slice(0, 8).map((j: any) => (
                <div key={j.job_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 dark:border-slate-800 p-3">
                  <div>
                    <div className="font-semibold">{j.job_name}</div>
                    <div className="text-slate-400">{j.processed_records} records • {formatLocalTime(j.created_at)}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span>{j.original_quality_score ?? 0}% → <strong>{j.final_quality_score ?? 0}%</strong></span>
                    <StatusBadge status={j.status} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    )
  }

  if (view === 'new') {
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold">New Cleaning Job</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Upload Excel, CSV, TSV, TXT, JSON, or XML files, choose worksheets/columns, and execute cleaning. State persists across tab switches.
            </p>
          </div>
          {uploadedInfo && (
            <Button size="sm" variant="secondary" onClick={resetCleaningDraft} disabled={isActiveJobRunning}>
              <Trash2 className="h-3.5 w-3.5" /> Clear Draft
            </Button>
          )}
        </div>

        {activeJobId && selectedJob && (
          <Card className="!p-0 border-cyan-500/30">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-xs font-semibold">
                  {isActiveJobRunning && <Loader2 className="h-4 w-4 animate-spin text-cyan-400" />}
                  <span>Job: {selectedJob.job_name}</span>
                  <StatusBadge status={selectedJob.status} />
                </div>
                <div className="text-xs text-slate-400">
                  Processed {(selectedJob.processed_records || 0).toLocaleString()}
                  {selectedJob.total_records ? ` / ${selectedJob.total_records.toLocaleString()}` : ''} records
                  {selectedJob.final_quality_score != null ? ` • Final Quality: ${selectedJob.final_quality_score}%` : ''}
                </div>
              </div>
              <div className="flex gap-2">
                {isActiveJobRunning && (
                  <Button size="sm" variant="danger" onClick={() => jobActionMut.mutate({ id: activeJobId, op: 'cancel' })}>
                    <XCircle className="h-3.5 w-3.5" /> Cancel
                  </Button>
                )}
                {selectedJob.status === 'Completed' && (
                  <Link to="/cleaning/quality">
                    <Button size="sm" variant="success">View Quality & Results</Button>
                  </Link>
                )}
              </div>
            </div>
            {isActiveJobRunning && (
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-navy-800">
                <div
                  className="h-full bg-gradient-to-r from-blue-500 to-cyan-400 transition-all duration-300"
                  style={{ width: `${Math.max(progressPct, 5)}%` }}
                />
              </div>
            )}
          </Card>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card title="1. Upload Dataset" subtitle="Drag & drop or browse local files" className="lg:col-span-1">
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={handleDrop}
              className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 dark:border-slate-700 p-6 text-center hover:border-cyan-500 transition-colors"
            >
              <Upload className="h-8 w-8 text-cyan-400 mb-2" />
              <p className="text-xs font-medium">Drop dataset file here</p>
              <input
                type="file"
                accept=".xlsx,.xls,.csv,.tsv,.txt,.json,.xml"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) uploadMutation.mutate(f)
                }}
                className="mt-3 text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-600 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white"
              />
            </div>

            {uploadedInfo && (
              <div className="mt-4 space-y-3 text-xs">
                <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 p-3 flex items-center gap-2 text-emerald-400">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span className="truncate font-medium">{uploadedInfo.original_name}</span>
                </div>
                {uploadedInfo.sheets?.length > 0 && (
                  <div>
                    <label className="block font-medium mb-1">Excel Worksheet</label>
                    <select
                      value={selectedSheet}
                      onChange={(e) => setCleaningDraft({ selectedSheet: e.target.value })}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5"
                    >
                      {uploadedInfo.sheets.map((s: string) => <option key={s} value={s} className="bg-navy-900">{s}</option>)}
                    </select>
                  </div>
                )}
                <div>
                  <label className="block font-medium mb-1">Columns ({selectedColumns.length} selected)</label>
                  <div className="max-h-40 overflow-y-auto space-y-1 rounded-lg border border-slate-200 dark:border-slate-800 p-2">
                    {(uploadedInfo.columns || []).map((c: string) => (
                      <label key={c} className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={selectedColumns.includes(c)}
                          onChange={(e) =>
                            setCleaningDraft({
                              selectedColumns: e.target.checked
                                ? [...selectedColumns, c]
                                : selectedColumns.filter((x) => x !== c),
                            })
                          }
                        />
                        <span className="truncate">{c}</span>
                      </label>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </Card>

          <Card title="2. Job Configuration & Preview" className="lg:col-span-2">
            {!uploadedInfo ? (
              <EmptyState icon={<FileSpreadsheet className="h-10 w-10" />} title="Upload a file to configure" description="Supported formats: XLSX, XLS, CSV, TSV, TXT, JSON, XML." />
            ) : (
              <div className="space-y-4 text-xs">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  <div>
                    <label className="block font-medium mb-1">Job Name</label>
                    <input value={jobName} onChange={(e) => setCleaningDraft({ jobName: e.target.value })} className="w-full rounded-lg border border-slate-700 bg-transparent px-2.5 py-1.5" />
                  </div>
                  <div>
                    <label className="block font-medium mb-1">Domain Template</label>
                    <select value={domain} onChange={(e) => setCleaningDraft({ domain: e.target.value })} className="w-full rounded-lg border border-slate-700 bg-transparent px-2.5 py-1.5">
                      <option value="Hotel" className="bg-navy-900">Hotel & OTA Travel</option>
                      <option value="General" className="bg-navy-900">General Business</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium mb-1">Export Format</label>
                    <select value={exportFormat} onChange={(e) => setCleaningDraft({ exportFormat: e.target.value })} className="w-full rounded-lg border border-slate-700 bg-transparent px-2.5 py-1.5">
                      <option value="xlsx" className="bg-navy-900">Excel (.xlsx)</option>
                      <option value="csv" className="bg-navy-900">CSV (.csv)</option>
                      <option value="tsv" className="bg-navy-900">TSV (.tsv)</option>
                      <option value="json" className="bg-navy-900">JSON (.json)</option>
                    </select>
                  </div>
                  <div className="flex items-end pb-1.5">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={useAi} onChange={(e) => setCleaningDraft({ useAi: e.target.checked })} />
                      <span>Use AI for semantic text</span>
                    </label>
                  </div>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => profileMutation.mutate()} disabled={profileMutation.isPending}>
                    {profileMutation.isPending ? 'Profiling...' : 'Profile First'}
                  </Button>
                  <Button size="sm" onClick={() => runJobMutation.mutate()} disabled={runJobMutation.isPending || isActiveJobRunning}>
                    <Play className="h-3.5 w-3.5" />
                    {isActiveJobRunning ? 'Processing in Background...' : runJobMutation.isPending ? 'Starting...' : 'Execute Cleaning Job'}
                  </Button>
                </div>
                {uploadedInfo.preview_rows?.length > 0 && (
                  <div className="overflow-x-auto max-h-60 border border-slate-800 rounded-lg p-2">
                    <div className="text-[11px] font-semibold text-slate-400 mb-1">Input Preview (First 10 Rows)</div>
                    <pre className="text-[11px]">{JSON.stringify(uploadedInfo.preview_rows, null, 2)}</pre>
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      </div>
    )
  }

  if (view === 'profiling') {
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold">Data Profiling Explorer</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Inspect column types, completeness, nulls, unique counts, languages, numeric distributions, and anomalies.
            </p>
          </div>
          <select
            value={effectiveJobId || ''}
            onChange={(e) => setCleaningDraft({ activeJobId: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-navy-900 px-3 py-1.5 text-xs"
          >
            <option value="">Select Job Profile...</option>
            {jobs.map((j: any) => <option key={j.job_id} value={j.job_id}>{j.job_name}</option>)}
          </select>
        </div>

        {!activeProfile ? (
          <EmptyState
            icon={<FileBarChart2 className="h-9 w-9" />}
            title="No profiling data selected"
            description="Run a cleaning job or click Profile First in New Cleaning Job to inspect detailed column telemetry."
          />
        ) : (
          <div className="space-y-6">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
              <Card className="!p-0"><div className="text-slate-400">Records</div><div className="text-xl font-bold">{activeProfile.summary.total_records}</div></Card>
              <Card className="!p-0"><div className="text-slate-400">Columns</div><div className="text-xl font-bold">{activeProfile.summary.total_columns}</div></Card>
              <Card className="!p-0"><div className="text-slate-400">Completeness</div><div className="text-xl font-bold text-emerald-400">{activeProfile.summary.data_completeness_pct}%</div></Card>
              <Card className="!p-0"><div className="text-slate-400">Candidate Keys</div><div className="text-sm font-mono mt-1">{(activeProfile.summary.candidate_primary_keys || []).join(', ') || 'None'}</div></Card>
            </div>

            <Card title="Column-by-Column Profile">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Column</th>
                      <th className="py-2 pr-3">Detected Type</th>
                      <th className="py-2 pr-3">Nulls / Empty</th>
                      <th className="py-2 pr-3">Unique / Dupes</th>
                      <th className="py-2 pr-3">Completeness</th>
                      <th className="py-2">Range / Stats</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {activeProfile.column_profiles.map((cp: any) => (
                      <tr key={cp.column_name}>
                        <td className="py-2 pr-3 font-semibold">{cp.column_name}</td>
                        <td className="py-2 pr-3 font-mono text-cyan-400">{cp.detected_type}</td>
                        <td className="py-2 pr-3">{cp.null_count} / {cp.empty_count}</td>
                        <td className="py-2 pr-3">{cp.unique_count} / {cp.duplicate_count}</td>
                        <td className="py-2 pr-3">{cp.completeness_pct}%</td>
                        <td className="py-2 font-mono text-[11px]">{cp.min_value ?? '—'} .. {cp.max_value ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            {activeProfile.anomalies?.length > 0 && (
              <Card title="Detected Pre-Cleaning Anomalies">
                <div className="space-y-2 text-xs">
                  {activeProfile.anomalies.map((a: any, i: number) => (
                    <div key={i} className="rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-amber-300">
                      <strong>[{a.column}]</strong> {a.message}
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </div>
        )}
      </div>
    )
  }

  if (view === 'jobs') {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-bold">Processing Jobs</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">Live progress and execution history of all data cleaning jobs.</p>
        </div>
        <Card title={`Cleaning Jobs (${jobs.length})`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Job Name</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Processed / Total</th>
                  <th className="py-2 pr-3">Corrected</th>
                  <th className="py-2 pr-3">Rejected</th>
                  <th className="py-2 pr-3">Quality (Orig → Final)</th>
                  <th className="py-2 pr-3">Created</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {jobs.map((j: any) => (
                  <tr key={j.job_id}>
                    <td className="py-2.5 pr-3 font-medium">
                      <Link
                        to="/cleaning/quality"
                        onClick={() => setCleaningDraft({ activeJobId: j.job_id })}
                        className="hover:text-cyan-400"
                      >
                        {j.job_name}
                      </Link>
                    </td>
                    <td className="py-2.5 pr-3"><StatusBadge status={j.status} /></td>
                    <td className="py-2.5 pr-3">{j.processed_records} / {j.total_records || '—'}</td>
                    <td className="py-2.5 pr-3 text-cyan-400">{j.corrected_records}</td>
                    <td className="py-2.5 pr-3 text-rose-400">{j.rejected_records}</td>
                    <td className="py-2.5 pr-3">{j.original_quality_score ?? 0}% → <strong>{j.final_quality_score ?? 0}%</strong></td>
                    <td className="py-2.5 pr-3">{formatLocalTime(j.created_at)}</td>
                    <td className="py-2.5 flex gap-1.5">
                      <Button size="sm" variant="secondary" title="Retry" onClick={() => jobActionMut.mutate({ id: j.job_id, op: 'retry' })}>
                        <RotateCcw className="h-3 w-3" />
                      </Button>
                      <Button size="sm" variant="danger" title="Cancel" onClick={() => jobActionMut.mutate({ id: j.job_id, op: 'cancel' })}>
                        <XCircle className="h-3 w-3" />
                      </Button>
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

  // view === 'quality'
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Quality Reports & Before/After Diff</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">Weighted dataset quality scores, modified cell highlights, and sanitized exports.</p>
        </div>
        <select
          value={effectiveJobId || ''}
          onChange={(e) => { setCleaningDraft({ activeJobId: e.target.value }); setPage(1) }}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-navy-900 px-3 py-1.5 text-xs"
        >
          <option value="">Select Job...</option>
          {jobs.map((j: any) => <option key={j.job_id} value={j.job_id}>{j.job_name}</option>)}
        </select>
      </div>

      {!effectiveJobId ? (
        <EmptyState title="No cleaning job available" description="Run a cleaning job first to view quality scores and before/after diffs." />
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
            <Card className="!p-0"><div className="text-[11px] text-slate-400">Original Score</div><div className="text-lg font-bold text-amber-400">{qualityData?.overall_original_score ?? selectedJob?.original_quality_score ?? 0}%</div></Card>
            <Card className="!p-0"><div className="text-[11px] text-slate-400">Final Score</div><div className="text-lg font-bold text-emerald-400">{qualityData?.overall_final_score ?? selectedJob?.final_quality_score ?? 0}%</div></Card>
            <Card className="!p-0"><div className="text-[11px] text-slate-400">Completeness</div><div className="text-lg font-bold">{qualityData?.completeness_score ?? 0}%</div></Card>
            <Card className="!p-0"><div className="text-[11px] text-slate-400">Validity</div><div className="text-lg font-bold">{qualityData?.validity_score ?? 0}%</div></Card>
            <Card className="!p-0"><div className="text-[11px] text-slate-400">Uniqueness</div><div className="text-lg font-bold">{qualityData?.uniqueness_score ?? 0}%</div></Card>
          </div>

          <Card title={`Exports (${selectedJob?.job_name || effectiveJobId})`} subtitle="Protected against spreadsheet formula injection">
            <div className="flex flex-wrap gap-2">
              {(jobDetail?.exports || []).map((ex: any) => (
                <Button key={ex.export_id} size="sm" variant="secondary" onClick={() => handleDownload(ex.file_name)}>
                  <Download className="h-3.5 w-3.5" /> {ex.file_name} ({ex.record_count})
                </Button>
              ))}
            </div>
          </Card>

          <Card
            title="Before & After Side-by-Side Comparison"
            action={
              <select
                value={statusFilter}
                onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
                className="rounded-lg border border-slate-700 bg-transparent px-2.5 py-1 text-xs"
              >
                <option value="" className="bg-navy-900">All Statuses</option>
                <option value="Clean" className="bg-navy-900">Clean</option>
                <option value="Corrected" className="bg-navy-900">Corrected</option>
                <option value="ReviewRequired" className="bg-navy-900">Review Required</option>
                <option value="Rejected" className="bg-navy-900">Rejected</option>
              </select>
            }
          >
            <div className="space-y-3">
              {(resultsData?.items || []).map((row: any) => (
                <div key={row.result_id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                  <div className="flex items-center justify-between mb-2">
                    <span className="font-mono font-semibold">Row #{row.row_index} • Score: {row.record_quality_score}%</span>
                    <StatusBadge status={row.record_status} />
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="rounded bg-slate-100 dark:bg-navy-950 p-2.5">
                      <div className="text-[10px] font-semibold uppercase text-slate-400 mb-1">Original</div>
                      {Object.entries(row.original_row).map(([k, v]) => (
                        <div key={k} className="flex gap-2 py-0.5"><span className="text-slate-500 min-w-[110px]">{k}:</span><span className="break-all">{String(v)}</span></div>
                      ))}
                    </div>
                    <div className="rounded bg-slate-100 dark:bg-navy-950 p-2.5">
                      <div className="text-[10px] font-semibold uppercase text-cyan-400 mb-1">Cleaned</div>
                      {Object.entries(row.cleaned_row).map(([k, v]) => {
                        const changed = !!row.changes?.[k]
                        return (
                          <div key={k} className={`flex gap-2 py-0.5 ${changed ? 'bg-cyan-500/15 px-1 rounded' : ''}`}>
                            <span className="text-slate-500 min-w-[110px]">{k}:</span>
                            <span className={`break-all ${changed ? 'text-cyan-300 font-medium' : ''}`}>{String(v)}</span>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4 flex items-center justify-between text-xs">
              <span>Total rows: {resultsData?.total ?? 0}</span>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                <Button size="sm" variant="secondary" disabled={(resultsData?.items?.length || 0) < 25} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          </Card>
        </>
      )}
    </div>
  )
}
