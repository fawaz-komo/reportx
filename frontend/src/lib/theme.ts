import { useSyncExternalStore } from 'react'

export type ThemePreference = 'system' | 'light' | 'dark'
export type ResolvedTheme = 'light' | 'dark'

const KEY = 'reportx.theme'
const listeners = new Set<() => void>()
const media = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null

export function readPreference(): ThemePreference {
  try { const v = localStorage.getItem(KEY); if (v === 'light' || v === 'dark' || v === 'system') return v } catch { /* storage can be blocked */ }
  return 'system'
}

export function resolve(pref: ThemePreference): ResolvedTheme {
  return pref === 'system' ? (media?.matches ? 'light' : 'dark') : pref
}

export function applyTheme(pref: ThemePreference = readPreference()): ResolvedTheme {
  const theme = resolve(pref)
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', theme === 'light' ? '#f3f6fa' : '#0b0e13')
  return theme
}

let fadeTimer: number | undefined
/** Briefly turn on colour transitions so switching theme crossfades instead of snapping. */
function crossfade(): void {
  const root = document.documentElement
  root.classList.add('theme-fade')
  window.clearTimeout(fadeTimer)
  fadeTimer = window.setTimeout(() => root.classList.remove('theme-fade'), 400)
}

export function setPreference(pref: ThemePreference): void {
  try { localStorage.setItem(KEY, pref) } catch { /* ignore: the choice then lasts until reload */ }
  crossfade()
  applyTheme(pref)
  listeners.forEach(l => l())
}

/** Follow the operating system while the preference is "system". Call once at start-up. */
export function initTheme(): void {
  applyTheme()
  media?.addEventListener('change', () => { if (readPreference() === 'system') { applyTheme(); listeners.forEach(l => l()) } })
}

const subscribe = (cb: () => void) => { listeners.add(cb); return () => { listeners.delete(cb) } }

export function useThemePreference(): ThemePreference {
  return useSyncExternalStore(subscribe, readPreference, () => 'system' as ThemePreference)
}

export function useResolvedTheme(): ResolvedTheme {
  return useSyncExternalStore(subscribe, () => (document.documentElement.dataset.theme === 'light' ? 'light' : 'dark'), () => 'dark' as ResolvedTheme)
}
