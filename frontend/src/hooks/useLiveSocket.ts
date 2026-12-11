import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useAppStore } from '@/stores/appStore'

export function useLiveSocket() {
  const [connected, setConnected] = useState(false)
  const queryClient = useQueryClient()
  const pushToast = useAppStore((s) => s.pushToast)
  const token = useAppStore((s) => s.token)

  useEffect(() => {
    if (!token) return
    let active = true
    let ws: WebSocket | null = null
    let timer: ReturnType<typeof setTimeout> | null = null

    const connect = () => {
      if (!active) return
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      ws = new WebSocket(`${proto}//${window.location.host}/ws/live`)
      ws.onopen = () => setConnected(true)
      ws.onclose = () => {
        setConnected(false)
        if (active) {
          timer = setTimeout(connect, 4000)
        }
      }
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          queryClient.invalidateQueries({ queryKey: ['dashboard'] })
          if (msg.event_type === 'scraper.heartbeat') {
            queryClient.invalidateQueries({ queryKey: ['scrapers'] })
          }
          if (msg.event_type === 'notification') {
            const p = msg.payload || {}
            pushToast({
              title: p.subject || 'Operational Alert',
              description: p.body,
              variant: p.severity === 'Critical' || p.severity === 'High' ? 'error' : 'warning',
            })
            queryClient.invalidateQueries({ queryKey: ['incidents'] })
          }
        } catch {
          // ignore malformed messages
        }
      }
    }

    connect()
    return () => {
      active = false
      if (timer) clearTimeout(timer)
      if (ws) ws.close()
    }
  }, [token, queryClient, pushToast])

  return { connected }
}
