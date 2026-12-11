import React from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Award,
  BarChart3,
  BellRing,
  BookMarked,
  Bot,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  CloudUpload,
  Cpu,
  Database,
  FileBarChart2,
  FolderDown,
  Gauge,
  GitCompareArrows,
  HeartPulse,
  History,
  Layers,
  LayoutGrid,
  ListChecks,
  LogOut,
  Moon,
  Radar,
  RefreshCw,
  ScrollText,
  ServerCog,
  Share2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Terminal,
  Users,
  WandSparkles,
  Webhook,
  Workflow,
} from 'lucide-react'
import { useAppStore } from '@/stores/appStore'
import { useLiveSocket } from '@/hooks/useLiveSocket'
import { ToastContainer } from '@/components/ui/Primitives'

interface NavItem {
  to: string
  label: string
  icon: React.ComponentType<{ className?: string }>
  iconColor: string
}

interface NavGroup {
  label: string
  badgeColor: string
  activeStyle: string
  items: NavItem[]
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: 'Overview',
    badgeColor: 'text-cyan-400',
    activeStyle:
      'bg-gradient-to-r from-cyan-500/20 via-blue-500/15 to-transparent text-cyan-700 dark:text-cyan-300 border-cyan-500/40 shadow-sm shadow-cyan-500/10',
    items: [
      { to: '/', label: 'Main Dashboard', icon: LayoutGrid, iconColor: 'text-cyan-400 bg-cyan-500/15' },
      { to: '/agents', label: 'AI Agent Center', icon: Bot, iconColor: 'text-sky-400 bg-sky-500/15' },
      { to: '/timeline', label: 'Activity Timeline', icon: Activity, iconColor: 'text-teal-400 bg-teal-500/15' },
    ],
  },
  {
    label: 'Data Intelligence',
    badgeColor: 'text-violet-400',
    activeStyle:
      'bg-gradient-to-r from-violet-500/20 via-fuchsia-500/15 to-transparent text-violet-700 dark:text-violet-300 border-violet-500/40 shadow-sm shadow-violet-500/10',
    items: [
      { to: '/cleaning', label: 'Data Cleaning Agent', icon: WandSparkles, iconColor: 'text-violet-400 bg-violet-500/15' },
      { to: '/cleaning/new', label: 'New Cleaning Job', icon: CloudUpload, iconColor: 'text-fuchsia-400 bg-fuchsia-500/15' },
      { to: '/cleaning/sources', label: 'Data Sources', icon: Database, iconColor: 'text-blue-400 bg-blue-500/15' },
      { to: '/cleaning/profiling', label: 'Data Profiling', icon: BarChart3, iconColor: 'text-emerald-400 bg-emerald-500/15' },
      { to: '/cleaning/rules', label: 'Validation Rules', icon: ShieldCheck, iconColor: 'text-teal-400 bg-teal-500/15' },
      { to: '/cleaning/templates', label: 'Cleaning Templates', icon: Layers, iconColor: 'text-indigo-400 bg-indigo-500/15' },
      { to: '/cleaning/jobs', label: 'Processing Jobs', icon: ListChecks, iconColor: 'text-cyan-400 bg-cyan-500/15' },
      { to: '/cleaning/reviews', label: 'Review Queue', icon: ClipboardCheck, iconColor: 'text-amber-400 bg-amber-500/15' },
      { to: '/cleaning/duplicates', label: 'Duplicate Management', icon: GitCompareArrows, iconColor: 'text-pink-400 bg-pink-500/15' },
      { to: '/cleaning/quality', label: 'Quality Reports', icon: Award, iconColor: 'text-emerald-400 bg-emerald-500/15' },
      { to: '/cleaning/dictionary', label: 'Correction Dictionary', icon: BookMarked, iconColor: 'text-purple-400 bg-purple-500/15' },
    ],
  },
  {
    label: 'Scraper Intelligence',
    badgeColor: 'text-amber-400',
    activeStyle:
      'bg-gradient-to-r from-amber-500/20 via-orange-500/15 to-transparent text-amber-700 dark:text-amber-300 border-amber-500/40 shadow-sm shadow-amber-500/10',
    items: [
      { to: '/scrapers', label: 'Scraper Monitoring', icon: Radar, iconColor: 'text-amber-400 bg-amber-500/15' },
      { to: '/scrapers/registry', label: 'Scraper Registry', icon: ServerCog, iconColor: 'text-orange-400 bg-orange-500/15' },
      { to: '/scrapers/live', label: 'Live Monitoring', icon: HeartPulse, iconColor: 'text-rose-400 bg-rose-500/15' },
      { to: '/scrapers/executions', label: 'Execution History', icon: History, iconColor: 'text-sky-400 bg-sky-500/15' },
      { to: '/scrapers/logs', label: 'Live Logs', icon: Terminal, iconColor: 'text-emerald-400 bg-emerald-500/15' },
      { to: '/incidents', label: 'Incident Management', icon: AlertTriangle, iconColor: 'text-rose-400 bg-rose-500/15' },
      { to: '/scrapers/recovery', label: 'Recovery History', icon: RefreshCw, iconColor: 'text-cyan-400 bg-cyan-500/15' },
    ],
  },
  {
    label: 'Automation',
    badgeColor: 'text-pink-400',
    activeStyle:
      'bg-gradient-to-r from-pink-500/20 via-rose-500/15 to-transparent text-pink-700 dark:text-pink-300 border-pink-500/40 shadow-sm shadow-pink-500/10',
    items: [
      { to: '/automation/workflows', label: 'n8n Workflows', icon: Workflow, iconColor: 'text-pink-400 bg-pink-500/15' },
      { to: '/automation/webhooks', label: 'Webhooks & Events', icon: Webhook, iconColor: 'text-fuchsia-400 bg-fuchsia-500/15' },
      { to: '/automation/events', label: 'Agent Communication', icon: Share2, iconColor: 'text-violet-400 bg-violet-500/15' },
    ],
  },
  {
    label: 'Reports',
    badgeColor: 'text-emerald-400',
    activeStyle:
      'bg-gradient-to-r from-emerald-500/20 via-teal-500/15 to-transparent text-emerald-700 dark:text-emerald-300 border-emerald-500/40 shadow-sm shadow-emerald-500/10',
    items: [
      { to: '/reports/daily', label: 'Daily & Summary Reports', icon: FileBarChart2, iconColor: 'text-emerald-400 bg-emerald-500/15' },
      { to: '/reports/exports', label: 'Export Center', icon: FolderDown, iconColor: 'text-teal-400 bg-teal-500/15' },
    ],
  },
  {
    label: 'Administration',
    badgeColor: 'text-indigo-400',
    activeStyle:
      'bg-gradient-to-r from-indigo-500/20 via-blue-500/15 to-transparent text-indigo-700 dark:text-indigo-300 border-indigo-500/40 shadow-sm shadow-indigo-500/10',
    items: [
      { to: '/admin/ai-providers', label: 'AI Provider Config', icon: Cpu, iconColor: 'text-indigo-400 bg-indigo-500/15' },
      { to: '/admin/notifications', label: 'Notification Settings', icon: BellRing, iconColor: 'text-amber-400 bg-amber-500/15' },
      { to: '/admin/users', label: 'Users & Roles', icon: Users, iconColor: 'text-blue-400 bg-blue-500/15' },
      { to: '/admin/audit', label: 'Audit Logs', icon: ScrollText, iconColor: 'text-cyan-400 bg-cyan-500/15' },
      { to: '/admin/settings', label: 'System Settings', icon: SlidersHorizontal, iconColor: 'text-violet-400 bg-violet-500/15' },
      { to: '/admin/health', label: 'System Health', icon: Gauge, iconColor: 'text-emerald-400 bg-emerald-500/15' },
    ],
  },
]

export function AppLayout() {
  const { user, theme, sidebarCollapsed, toggleTheme, toggleSidebar, clearAuth } = useAppStore()
  const { connected } = useLiveSocket()
  const navigate = useNavigate()

  const handleLogout = () => {
    clearAuth()
    navigate('/login')
  }

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 dark:bg-navy-950 text-slate-900 dark:text-slate-100">
      {/* Collapsible Animated Colorful Sidebar */}
      <aside
        className={`flex flex-col border-r border-slate-200 dark:border-slate-800/80 bg-white/95 dark:bg-navy-900/95 backdrop-blur-md transition-all duration-300 ${
          sidebarCollapsed ? 'w-16' : 'w-64'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200 dark:border-slate-800/80 px-3.5">
          {!sidebarCollapsed && (
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 via-cyan-500 to-emerald-400 text-white font-bold text-sm shadow-md shadow-cyan-500/25">
                <Sparkles className="h-4 w-4 animate-pulse" />
              </div>
              <div>
                <div className="text-sm font-bold tracking-tight bg-gradient-to-r from-blue-500 via-cyan-400 to-emerald-400 bg-clip-text text-transparent">
                  Workforce Hub
                </div>
                <div className="text-[10px] text-cyan-500 font-semibold uppercase tracking-wider">Command Center</div>
              </div>
            </div>
          )}
          <button
            onClick={toggleSidebar}
            className="rounded-lg p-1.5 text-slate-500 hover:text-cyan-400 hover:bg-cyan-500/10 transition-all duration-200 hover:scale-105"
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              {!sidebarCollapsed && (
                <div className={`px-2.5 mb-1.5 text-[10px] font-bold uppercase tracking-wider ${group.badgeColor}`}>
                  {group.label}
                </div>
              )}
              <div className="space-y-1">
                {group.items.map((item) => {
                  const Icon = item.icon
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/' || item.to === '/cleaning' || item.to === '/scrapers'}
                      className={({ isActive }) =>
                        `group flex items-center gap-2.5 rounded-xl border px-2 py-1.5 text-xs font-medium transition-all duration-200 ${
                          isActive
                            ? `${group.activeStyle} translate-x-0.5`
                            : 'border-transparent text-slate-600 dark:text-slate-300 hover:bg-slate-100/90 dark:hover:bg-navy-800/70 hover:translate-x-0.5'
                        }`
                      }
                      title={item.label}
                    >
                      {({ isActive }) => (
                        <>
                          <span
                            className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-lg transition-transform duration-200 group-hover:scale-110 group-hover:-rotate-3 ${
                              item.iconColor
                            } ${isActive ? 'ring-1 ring-current/40 scale-105' : ''}`}
                          >
                            <Icon className="h-3.5 w-3.5" />
                          </span>
                          {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
                        </>
                      )}
                    </NavLink>
                  )
                })}
              </div>
            </div>
          ))}
        </nav>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <header className="flex h-14 items-center justify-between border-b border-slate-200 dark:border-slate-800/80 bg-white/85 dark:bg-navy-900/85 backdrop-blur-md px-6">
          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition-all ${
                connected
                  ? 'bg-emerald-500/15 text-emerald-500 border border-emerald-500/35 shadow-sm shadow-emerald-500/15'
                  : 'bg-amber-500/15 text-amber-500 border border-amber-500/35'
              }`}
            >
              <span className={`h-2 w-2 rounded-full ${connected ? 'bg-emerald-400 animate-ping' : 'bg-amber-400 animate-pulse'}`} />
              {connected ? 'Live Telemetry Connected' : 'Reconnecting Telemetry'}
            </span>
            <span className="hidden md:inline rounded-full border border-slate-200 dark:border-slate-800 px-2.5 py-0.5 text-[11px] text-slate-500 dark:text-slate-400">
              TZ: Asia/Kolkata
            </span>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={toggleTheme}
              className="rounded-xl border border-slate-200 dark:border-slate-800 p-2 text-slate-500 hover:border-amber-400/50 hover:bg-amber-500/10 transition-all duration-200 hover:rotate-12"
              title="Toggle theme"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4 text-indigo-500" />}
            </button>
            <div className="hidden sm:flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-cyan-500 text-xs font-bold text-white shadow">
                {(user?.full_name || user?.username || 'A').slice(0, 1).toUpperCase()}
              </div>
              <div className="flex flex-col text-left">
                <span className="text-xs font-semibold">{user?.full_name || user?.username}</span>
                <span className="text-[10px] text-cyan-500 font-medium">{user?.roles?.join(', ')}</span>
              </div>
            </div>
            <button
              onClick={handleLogout}
              className="group inline-flex items-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-semibold text-rose-500 hover:bg-rose-500 hover:text-white transition-all duration-200 active:scale-95"
            >
              <LogOut className="h-3.5 w-3.5 transition-transform group-hover:-translate-x-0.5" />
              Sign Out
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
      <ToastContainer />
    </div>
  )
}
