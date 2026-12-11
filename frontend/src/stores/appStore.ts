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
const hasSession = typeof window !== 'undefined' && typeof window.sessionStorage !== 'undefined'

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
    if (hasStorage) {
      window.localStorage.setItem('awh_token', token)
      window.localStorage.setItem('awh_refresh', refreshToken)
      window.localStorage.setItem('awh_user', JSON.stringify(user))
    }
    set({ token, refreshToken, user })
  },
  clearAuth: () => {
    if (hasStorage) {
      window.localStorage.removeItem('awh_token')
      window.localStorage.removeItem('awh_refresh')
      window.localStorage.removeItem('awh_user')
    }
    set({ token: null, refreshToken: null, user: null })
  },
  toggleTheme: () =>
    set((s) => {
      const next = s.theme === 'dark' ? 'light' : 'dark'
      if (hasStorage) window.localStorage.setItem('awh_theme', next)
      if (typeof document !== 'undefined') {
        document.documentElement.classList.toggle('dark', next === 'dark')
      }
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

export interface CleaningDraftState {
  uploadedInfo: any | null
  selectedSheet: string
  selectedColumns: string[]
  domain: string
  jobName: string
  useAi: boolean
  exportFormat: string
  profileResult: any | null
  activeJobId: string | null
  setCleaningDraft: (patch: Partial<Omit<CleaningDraftState, 'setCleaningDraft' | 'resetCleaningDraft'>>) => void
  resetCleaningDraft: () => void
}

const CLEANING_DRAFT_KEY = 'awh_cleaning_draft_v1'

function loadSessionDraft(): Partial<CleaningDraftState> {
  if (!hasSession) return {}
  try {
    const raw = window.sessionStorage.getItem(CLEANING_DRAFT_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

function saveSessionDraft(state: CleaningDraftState) {
  if (!hasSession) return
  try {
    const { setCleaningDraft: _a, resetCleaningDraft: _b, ...serializable } = state
    window.sessionStorage.setItem(CLEANING_DRAFT_KEY, JSON.stringify(serializable))
  } catch {
    // ignore storage quota errors
  }
}

const initialDraft = loadSessionDraft()

export const useWorkspaceStore = create<CleaningDraftState>((set) => ({
  uploadedInfo: initialDraft.uploadedInfo ?? null,
  selectedSheet: initialDraft.selectedSheet ?? '',
  selectedColumns: initialDraft.selectedColumns ?? [],
  domain: initialDraft.domain ?? 'Hotel',
  jobName: initialDraft.jobName ?? '',
  useAi: initialDraft.useAi ?? true,
  exportFormat: initialDraft.exportFormat ?? 'xlsx',
  profileResult: initialDraft.profileResult ?? null,
  activeJobId: initialDraft.activeJobId ?? null,
  setCleaningDraft: (patch) =>
    set((s) => {
      const next = { ...s, ...patch }
      saveSessionDraft(next)
      return next
    }),
  resetCleaningDraft: () =>
    set((s) => {
      const next: CleaningDraftState = {
        ...s,
        uploadedInfo: null,
        selectedSheet: '',
        selectedColumns: [],
        domain: 'Hotel',
        jobName: '',
        useAi: true,
        exportFormat: 'xlsx',
        profileResult: null,
        activeJobId: null,
      }
      saveSessionDraft(next)
      return next
    }),
}))
