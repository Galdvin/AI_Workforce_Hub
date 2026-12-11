import { useAppStore } from '@/stores/appStore'

const API_BASE = '/api/v1'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function apiRequest<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const { token, refreshToken, setAuth, user, clearAuth } = useAppStore.getState()
  const isAuthEndpoint = path.startsWith('/auth/login') || path.startsWith('/auth/refresh')

  const makeFetch = (authToken: string | null) => {
    const headers = new Headers(init.headers)
    if (authToken && !isAuthEndpoint) {
      headers.set('Authorization', `Bearer ${authToken}`)
    }
    if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json')
    }
    return fetch(`${API_BASE}${path}`, { ...init, headers })
  }

  let res = await makeFetch(token)

  // Attempt silent token refresh once for non-auth endpoints
  if (res.status === 401 && !isAuthEndpoint && refreshToken && user) {
    try {
      const refreshRes = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })
      if (refreshRes.ok) {
        const refreshed = await refreshRes.json()
        setAuth(refreshed.access_token, refreshToken, user)
        res = await makeFetch(refreshed.access_token)
      }
    } catch {
      // fall through to 401 handling
    }
  }

  if (res.status === 401 && !isAuthEndpoint) {
    clearAuth()
    throw new ApiError(401, 'Session expired. Please sign in again.')
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const err = await res.json()
      msg = err.detail || err.message || msg
    } catch {
      // ignore parse failure
    }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export function formatLocalTime(iso?: string | null): string {
  if (!iso) return '—'
  try {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(iso))
  } catch {
    return iso
  }
}
