import React from 'react'
import { AlertCircle, CheckCircle2, Info, X, AlertTriangle } from 'lucide-react'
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
      className={`rounded-xl border border-slate-200 dark:border-slate-800/80 bg-white dark:bg-navy-900/90 shadow-sm backdrop-blur-sm ${className}`}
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
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost' | 'success'
  size?: 'sm' | 'md'
}) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-cyan-500/50 disabled:opacity-50 disabled:cursor-not-allowed'
  const sizes = size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-3.5 py-2 text-sm'
  const variants: Record<string, string> = {
    primary: 'bg-gradient-to-r from-blue-600 to-cyan-600 text-white hover:from-blue-500 hover:to-cyan-500 shadow-sm',
    secondary:
      'border border-slate-300 dark:border-slate-700 bg-white dark:bg-navy-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-navy-700',
    danger: 'bg-rose-600 text-white hover:bg-rose-500',
    success: 'bg-emerald-600 text-white hover:bg-emerald-500',
    ghost: 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800',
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
  if (['healthy', 'completed', 'approved', 'resolved', 'succeeded', 'delivered', 'clean'].includes(s)) {
    cls = 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30'
  } else if (['running', 'scheduled', 'recovering', 'acknowledged', 'queued', 'corrected'].includes(s)) {
    cls = 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/30'
  } else if (['warning', 'delayed', 'pending', 'reviewrequired', 'investigating', 'medium', 'low'].includes(s)) {
    cls = 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30'
  } else if (
    ['failed', 'critical', 'stalled', 'rejected', 'error', 'high', 'authentication required', 'access restricted', 'awaiting manual action'].includes(s)
  ) {
    cls = 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border-rose-500/30'
  }
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status}
    </span>
  )
}

export function Skeleton({ className = 'h-6 w-full' }: { className?: string }) {
  return <div className={`animate-pulse rounded-lg bg-slate-200 dark:bg-navy-800 ${className}`} />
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
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center">
      {icon && <div className="mb-3 text-slate-400 dark:text-slate-500">{icon}</div>}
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
            ? 'border-emerald-500/40'
            : t.variant === 'error'
            ? 'border-rose-500/40'
            : t.variant === 'warning'
            ? 'border-amber-500/40'
            : 'border-cyan-500/40'
        return (
          <div
            key={t.id}
            className={`flex items-start gap-3 rounded-xl border ${ring} bg-white dark:bg-navy-900 p-3.5 shadow-xl`}
          >
            <Icon className="h-5 w-5 shrink-0 text-cyan-400 mt-0.5" />
            <div className="flex-1 min-w-0">
              <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{t.title}</p>
              {t.description && <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 truncate">{t.description}</p>}
            </div>
            <button onClick={() => dismiss(t.id)} className="text-slate-400 hover:text-slate-200">
              <X className="h-4 w-4" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
