import type { Bar, Health, Regime, RunsInfo, Settings, Signal, Stats } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  if (!r.ok) {
    let msg = r.statusText
    try {
      const body = await r.json()
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* keep statusText */ }
    throw new ApiError(r.status, msg)
  }
  return r.json() as Promise<T>
}

const qs = (p: Record<string, string | undefined>) => {
  const e = Object.entries(p).filter(([, v]) => v)
  return e.length ? `?${new URLSearchParams(e as [string, string][])}` : ''
}

export const getHealth = () => req<Health>('/health')
export const getRegime = () => req<Record<'stocks' | 'crypto', Regime | null>>('/regime')
export const getSignals = (p: { market?: string; status?: string; date?: string } = {}) =>
  req<Signal[]>(`/signals${qs(p)}`)
export const getSignal = (id: number | string) => req<Signal>(`/signals/${id}`)
export const getBars = (id: number | string, days = 250) => req<Bar[]>(`/signals/${id}/bars?days=${days}`)
export const getStats = (p: { market?: string; setup?: string } = {}) => req<Stats>(`/stats${qs(p)}`)
export const getRuns = () => req<RunsInfo>('/runs')
export const startRun = (market: string) => req<{ started: boolean }>(`/runs/${market}`, { method: 'POST' })
export const getSettings = () => req<Settings>('/settings')
export const putSettings = (patch: Partial<Settings>) =>
  req<Settings>('/settings', { method: 'PUT', body: JSON.stringify(patch) })
