import { useCallback, useEffect, useState } from 'react'
import { authApi } from '../services/auth'
import { useAuthStore } from '../store/auth'

export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'dipn-theme'

function readStored(): Theme | null {
  const v = localStorage.getItem(STORAGE_KEY)
  return v === 'dark' || v === 'light' ? v : null
}

function systemPrefersDark(): boolean {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
}

function applyTheme(t: Theme) {
  document.documentElement.setAttribute('data-theme', t)
}

/**
 * Source of truth:
 *  1. localStorage (per-device override) — wins if set
 *  2. user.dark_mode from the server — used at first boot if no localStorage
 *  3. system preference — last resort
 *
 * When the user toggles, we write localStorage immediately for instant feedback
 * AND PATCH /auth/me so the same preference travels across devices.
 */
export function useTheme() {
  const user = useAuthStore((s) => s.user)
  const status = useAuthStore((s) => s.status)
  const hydrated = useAuthStore((s) => s.hydrated)

  const [theme, setThemeState] = useState<Theme>(() => {
    const stored = readStored()
    if (stored) return stored
    // Fall back to system if nothing stored yet (user might be unauth).
    return systemPrefersDark() ? 'dark' : 'light'
  })

  // Keep the DOM in sync.
  useEffect(() => {
    applyTheme(theme)
  }, [theme])

  // After hydration, if there's no localStorage entry yet but the server has a
  // preference, honour the server.
  useEffect(() => {
    if (!hydrated || status !== 'authenticated' || !user) return
    if (readStored() !== null) return // user already has a per-device choice
    const fromServer: Theme = user.dark_mode ? 'dark' : 'light'
    if (fromServer !== theme) setThemeState(fromServer)
  }, [hydrated, status, user, theme])

  const setTheme = useCallback(
    (next: Theme) => {
      setThemeState(next)
      localStorage.setItem(STORAGE_KEY, next)
      // Best-effort server sync; ignore errors (network, not logged in, etc.)
      if (useAuthStore.getState().status === 'authenticated') {
        authApi
          .updateProfile({ dark_mode: next === 'dark' })
          .then((updated) => useAuthStore.setState({ user: updated }))
          .catch(() => undefined)
      }
    },
    [],
  )

  const toggle = useCallback(() => {
    setTheme(theme === 'dark' ? 'light' : 'dark')
  }, [theme, setTheme])

  return { theme, setTheme, toggle }
}
