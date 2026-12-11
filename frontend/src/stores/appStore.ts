import { create } from 'zustand'

export interface UserProfile {
  user_id: string
  username: string
  email: string
  full_name: string
  roles: string[]
  permissions?: string[]
}

export interface ToastItem {
  id: string
  title: string
  description?: string
  variant: 'info' | 'success' | 'warning' | 'error'
}

interface AppState {
  token: string | null
  refreshToken: string | null
  user: UserProfile | null
  theme: 'dark' | 'light'
  sidebarCollapsed: boolean
  toasts: ToastItem[]
  setAuth: (token: string, refreshToken: string, user: UserProfile) => void
  clearAuth: () => void
  toggleTheme: () => void
  toggleSidebar: () => void
  pushToast: (toast: Omit<ToastItem, 'id'>) => void
  dismissToast: (id: string) => void
}

const hasStorage = typeof window !== 'undefined' && typeof window.localStorage !== 'undefined'

const storedTheme = ((hasStorage ? window.localStorage.getItem('awh_theme') : null) as 'dark' | 'light') || 'dark'
if (typeof document !== 'undefined') {
  document.documentElement.classList.toggle('dark', storedTheme === 'dark')
}

export const useAppStore = create<AppState>((set) => ({
  token: hasStorage ? window.localStorage.getItem('awh_token') : null,
  refreshToken: hasStorage ? window.localStorage.getItem('awh_refresh') : null,
  user: (() => {
    try {
      const raw = hasStorage ? window.localStorage.getItem('awh_user') : null
      return raw ? (JSON.parse(raw) as UserProfile) : null
    } catch {
      return null
    }
  })(),
  theme: storedTheme,
  sidebarCollapsed: false,
  toasts: [],
  setAuth: (token, refreshToken, user) => {
    localStorage.setItem('awh_token', token)
    localStorage.setItem('awh_refresh', refreshToken)
    localStorage.setItem('awh_user', JSON.stringify(user))
    set({ token, refreshToken, user })
  },
  clearAuth: () => {
    localStorage.removeItem('awh_token')
    localStorage.removeItem('awh_refresh')
    localStorage.removeItem('awh_user')
    set({ token: null, refreshToken: null, user: null })
  },
  toggleTheme: () =>
    set((s) => {
      const next = s.theme === 'dark' ? 'light' : 'dark'
      localStorage.setItem('awh_theme', next)
      document.documentElement.classList.toggle('dark', next === 'dark')
      return { theme: next }
    }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  pushToast: (toast) =>
    set((s) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
      setTimeout(() => {
        useAppStore.getState().dismissToast(id)
      }, 4500)
      return { toasts: [...s.toasts.slice(-4), { ...toast, id }] }
    }),
  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}))
