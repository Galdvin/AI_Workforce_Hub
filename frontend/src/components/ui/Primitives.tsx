import React from 'react'
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import { useAppStore } from '@/stores/appStore'

export function Card({
  children,
  className = '',
  title,
  subtitle,
  action,
}: {
  children: React.ReactNode
  className?: string
  title?: string
  subtitle?: string
  action?: React.ReactNode
}) {
  return (
    <div
      className={`animate-soft-pop rounded-2xl border border-slate-200/90 dark:border-slate-800/80 bg-white/95 dark:bg-navy-900/90 shadow-sm hover:shadow-md hover:border-cyan-500/25 transition-all duration-200 backdrop-blur-sm ${className}`}
    >
      {(title || action) && (
        <div className="flex items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800/80 px-5 py-3.5">
          <div>
            {title && <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>}
            {subtitle && <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      <div className="p-5">{children}</div>
    </div>
  )
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  className = '',
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost' | 'success' | 'accent'
  size?: 'sm' | 'md'
}) {
  const base =
    'group btn-shimmer inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-all duration-200 hover:-translate-y-0.5 active:translate-y-0 active:scale-[0.97] focus:outline-none focus:ring-2 focus:ring-cyan-400/50 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0'
  const sizes = size === 'sm' ? 'px-3 py-1.5 text-xs' : 'px-4 py-2 text-sm'
  const variants: Record<string, string> = {
    primary:
      'bg-gradient-to-r from-blue-600 via-cyan-500 to-teal-500 text-white shadow-md shadow-cyan-500/20 hover:shadow-lg hover:shadow-cyan-500/35',
    accent:
      'bg-gradient-to-r from-violet-600 via-fuchsia-500 to-pink-500 text-white shadow-md shadow-fuchsia-500/20 hover:shadow-lg hover:shadow-fuchsia-500/35',
    secondary:
      'border border-slate-300/90 dark:border-slate-700/80 bg-white/90 dark:bg-navy-800/90 text-slate-700 dark:text-slate-200 hover:border-cyan-500/50 hover:bg-slate-50 dark:hover:bg-navy-700/90 shadow-sm',
    danger:
      'bg-gradient-to-r from-rose-600 to-pink-600 text-white shadow-md shadow-rose-500/20 hover:shadow-lg hover:shadow-rose-500/35',
    success:
      'bg-gradient-to-r from-emerald-600 to-teal-500 text-white shadow-md shadow-emerald-500/20 hover:shadow-lg hover:shadow-emerald-500/35',
    ghost:
      'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800/80',
  }
  return (
    <button className={`${base} ${sizes} ${variants[variant]} ${className}`} {...props}>
      {children}
    </button>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const s = (status || 'Unknown').toLowerCase()
  let cls = 'bg-slate-500/15 text-slate-600 dark:text-slate-300 border-slate-500/30'
  let pulse = false

  if (['healthy', 'completed', 'approved', 'resolved', 'succeeded', 'delivered', 'clean'].includes(s)) {
    cls = 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/35 shadow-sm shadow-emerald-500/10'
  } else if (['running', 'recovering', 'queued'].includes(s)) {
    cls = 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/40 shadow-sm shadow-cyan-500/15'
    pulse = true
  } else if (['scheduled', 'acknowledged', 'corrected', 'hotel', 'general'].includes(s)) {
    cls = 'bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border-indigo-500/35'
  } else if (['warning', 'delayed', 'pending', 'reviewrequired', 'investigating', 'medium', 'low'].includes(s)) {
    cls = 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40 shadow-sm shadow-amber-500/10'
  } else if (
    ['failed', 'critical', 'stalled', 'rejected', 'error', 'high', 'authentication required', 'access restricted', 'awaiting manual action'].includes(s)
  ) {
    cls = 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/40 shadow-sm shadow-rose-500/15'
    pulse = ['failed', 'critical', 'stalled'].includes(s)
  }

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-all ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full bg-current ${pulse ? 'animate-ping' : ''}`} />
      {status}
    </span>
  )
}

export function Skeleton({ className = 'h-6 w-full' }: { className?: string }) {
  return <div className={`animate-pulse rounded-xl bg-slate-200 dark:bg-navy-800 ${className}`} />
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: React.ReactNode
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="animate-soft-pop flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 dark:border-slate-700/80 bg-slate-50/50 dark:bg-navy-950/40 p-10 text-center">
      {icon && (
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-500/15 to-blue-500/15 text-cyan-400">
          {icon}
        </div>
      )}
      <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ToastContainer() {
  const toasts = useAppStore((s) => s.toasts)
  const dismiss = useAppStore((s) => s.dismissToast)
  if (toasts.length === 0) return null

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm w-full">
      {toasts.map((t) => {
        const Icon =
          t.variant === 'success'
            ? CheckCircle2
            : t.variant === 'error'
            ? AlertCircle
            : t.variant === 'warning'
            ? AlertTriangle
            : Info
        const ring =
          t.variant === 'success'
            ? 'border-emerald-500/50 shadow-emerald-500/15'
            : t.variant === 'error'
            ? 'border-rose-500/50 shadow-rose-500/15'
            : t.variant === 'warning'
            ? 'border-amber-500/50 shadow-amber-500/15'
            : 'border-cyan-500/50 shadow-cyan-500/15'
        const iconColor =
          t.variant === 'success'
            ? 'text-emerald-400'
            : t.variant === 'error'
            ? 'text-rose-400'
            : t.variant === 'warning'
            ? 'text-amber-400'
            : 'text-cyan-400'
        return (
          <div
            key={t.id}
            className={`animate-soft-pop flex items-start gap-3 rounded-2xl border ${ring} bg-white dark:bg-navy-900/95 p-3.5 shadow-xl backdrop-blur`}
          >
            <Icon className={`h-5 w-5 shrink-0 ${iconColor} mt-0.5`} />
            <div className="flex-1 min-w-0">
              <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{t.title}</p>
              {t.description && <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 truncate">{t.description}</p>}
            </div>
            <button onClick={() => dismiss(t.id)} className="text-slate-400 hover:text-slate-200 transition-colors">
              <X className="h-4 w-4" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
