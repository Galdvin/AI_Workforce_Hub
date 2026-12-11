import React from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileBarChart2,
  FileSpreadsheet,
  FolderKanban,
  GitMerge,
  HeartPulse,
  History,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Moon,
  Network,
  PlayCircle,
  Radar,
  ScrollText,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
  Terminal,
  Upload,
  Users,
  Webhook,
  Workflow,
  Bell,
  BookOpen,
} from 'lucide-react'
import { useAppStore } from '@/stores/appStore'
import { useLiveSocket } from '@/hooks/useLiveSocket'
import { ToastContainer } from '@/components/ui/Primitives'

interface NavGroup {
  label: string
  items: { to: string; label: string; icon: React.ComponentType<{ className?: string }> }[]
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: 'Overview',
    items: [
      { to: '/', label: 'Main Dashboard', icon: LayoutDashboard },
      { to: '/agents', label: 'AI Agent Center', icon: Bot },
      { to: '/timeline', label: 'Activity Timeline', icon: Activity },
    ],
  },
  {
    label: 'Data Intelligence',
    items: [
      { to: '/cleaning', label: 'Data Cleaning Agent', icon: Sparkles },
      { to: '/cleaning/new', label: 'New Cleaning Job', icon: Upload },
      { to: '/cleaning/sources', label: 'Data Sources', icon: Database },
      { to: '/cleaning/profiling', label: 'Data Profiling', icon: FileBarChart2 },
      { to: '/cleaning/rules', label: 'Validation Rules', icon: ShieldCheck },
      { to: '/cleaning/templates', label: 'Cleaning Templates', icon: FolderKanban },
      { to: '/cleaning/jobs', label: 'Processing Jobs', icon: ListChecks },
      { to: '/cleaning/reviews', label: 'Review Queue', icon: CheckSquare },
      { to: '/cleaning/duplicates', label: 'Duplicate Management', icon: GitMerge },
      { to: '/cleaning/quality', label: 'Quality Reports', icon: FileSpreadsheet },
      { to: '/cleaning/dictionary', label: 'Correction Dictionary', icon: BookOpen },
    ],
  },
  {
    label: 'Scraper Intelligence',
    items: [
      { to: '/scrapers', label: 'Scraper Monitoring', icon: Radar },
      { to: '/scrapers/registry', label: 'Scraper Registry', icon: PlayCircle },
      { to: '/scrapers/live', label: 'Live Monitoring', icon: HeartPulse },
      { to: '/scrapers/executions', label: 'Execution History', icon: History },
      { to: '/scrapers/logs', label: 'Live Logs', icon: Terminal },
      { to: '/incidents', label: 'Incident Management', icon: AlertTriangle },
      { to: '/scrapers/recovery', label: 'Recovery History', icon: Activity },
    ],
  },
  {
    label: 'Automation',
    items: [
      { to: '/automation/workflows', label: 'n8n Workflows', icon: Workflow },
      { to: '/automation/webhooks', label: 'Webhooks & Events', icon: Webhook },
      { to: '/automation/events', label: 'Agent Communication', icon: Network },
    ],
  },
  {
    label: 'Reports',
    items: [
      { to: '/reports/daily', label: 'Daily & Summary Reports', icon: FileBarChart2 },
      { to: '/reports/exports', label: 'Export Center', icon: FileSpreadsheet },
    ],
  },
  {
    label: 'Administration',
    items: [
      { to: '/admin/ai-providers', label: 'AI Provider Config', icon: Cpu },
      { to: '/admin/notifications', label: 'Notification Settings', icon: Bell },
      { to: '/admin/users', label: 'Users & Roles', icon: Users },
      { to: '/admin/audit', label: 'Audit Logs', icon: ScrollText },
      { to: '/admin/settings', label: 'System Settings', icon: Settings },
      { to: '/admin/health', label: 'System Health', icon: KeyRound },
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
      {/* Collapsible Sidebar */}
      <aside
        className={`flex flex-col border-r border-slate-200 dark:border-slate-800/80 bg-white dark:bg-navy-900 transition-all duration-200 ${
          sidebarCollapsed ? 'w-16' : 'w-64'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200 dark:border-slate-800/80 px-3.5">
          {!sidebarCollapsed && (
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-cyan-500 text-white font-bold text-sm shadow">
                AI
              </div>
              <div>
                <div className="text-sm font-bold tracking-tight">Workforce Hub</div>
                <div className="text-[10px] text-cyan-500 font-medium uppercase tracking-wider">Command Center</div>
              </div>
            </div>
          )}
          <button
            onClick={toggleSidebar}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-navy-800"
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              {!sidebarCollapsed && (
                <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                  {group.label}
                </div>
              )}
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === '/' || item.to === '/cleaning' || item.to === '/scrapers'}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                          isActive
                            ? 'bg-gradient-to-r from-blue-600/15 to-cyan-500/15 text-blue-600 dark:text-cyan-400 border border-cyan-500/20'
                            : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-navy-800/70'
                        }`
                      }
                      title={item.label}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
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
        <header className="flex h-14 items-center justify-between border-b border-slate-200 dark:border-slate-800/80 bg-white/80 dark:bg-navy-900/80 backdrop-blur px-6">
          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                connected
                  ? 'bg-emerald-500/15 text-emerald-500 border border-emerald-500/30'
                  : 'bg-amber-500/15 text-amber-500 border border-amber-500/30'
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${connected ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`} />
              {connected ? 'Live Telemetry Connected' : 'Reconnecting Telemetry'}
            </span>
            <span className="hidden md:inline text-xs text-slate-500 dark:text-slate-400">TZ: Asia/Kolkata</span>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={toggleTheme}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-navy-800"
              title="Toggle theme"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
            </button>
            <div className="hidden sm:flex flex-col text-right">
              <span className="text-xs font-semibold">{user?.full_name || user?.username}</span>
              <span className="text-[10px] text-slate-500 dark:text-slate-400">{user?.roles?.join(', ')}</span>
            </div>
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:hover:bg-navy-800"
            >
              <LogOut className="h-3.5 w-3.5" />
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
