import { useSyncExternalStore } from 'react'

/** Dark or light. The choice is kept in this browser; with none, the system's preference is used.
 *  index.html applies it before the first paint (no flash); this keeps React in step with it. */
export type Theme = 'dark' | 'light'
const KEY = 'tv2-theme'
const listeners = new Set<() => void>()

function stored(): Theme | null {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : null
  } catch {
    return null
  }
}

function system(): Theme {
  return typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

export function currentTheme(): Theme {
  return stored() ?? system()
}

export function applyTheme(t: Theme) {
  const el = document.documentElement
  el.classList.toggle('light', t === 'light')
  el.classList.toggle('dark', t === 'dark')
}

export function setTheme(t: Theme) {
  try {
    localStorage.setItem(KEY, t)
  } catch { /* private mode: still switch for this visit */ }
  applyTheme(t)
  listeners.forEach((l) => l())
}

function subscribe(l: () => void) {
  listeners.add(l)
  const mq = typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: light)') : null
  const onSystem = () => { if (!stored()) { applyTheme(system()); l() } }
  mq?.addEventListener?.('change', onSystem)
  return () => { listeners.delete(l); mq?.removeEventListener?.('change', onSystem) }
}

export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, currentTheme, () => 'dark')
}

/** A theme colour as a plain value, for canvas charts that cannot read CSS variables. */
export function cssColor(name: string, fallback: string): string {
  if (typeof document === 'undefined') return fallback
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return v || fallback
}
