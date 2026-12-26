'use client'

import { useCallback, useSyncExternalStore } from 'react'

export const THEME_KEY = 'wallvision-theme'

/** Runs in <head> before the first paint, so the page never flashes in the wrong theme. */
export const THEME_SCRIPT = `
try { var t = localStorage.getItem('${THEME_KEY}') } catch (e) {}
if (t ? t === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches)
  document.documentElement.classList.add('dark')
`

function subscribe(onChange) {
  const observer = new MutationObserver(onChange)
  observer.observe(document.documentElement, { attributeFilter: ['class'] })
  return () => observer.disconnect()
}

const current = () => (document.documentElement.classList.contains('dark') ? 'dark' : 'light')

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, current, () => 'light')

  const toggleTheme = useCallback(() => {
    const next = current() === 'dark' ? 'light' : 'dark'
    document.documentElement.classList.toggle('dark', next === 'dark')
    try {
      localStorage.setItem(THEME_KEY, next)
    } catch {
      // Storage can be blocked. The theme then lasts until the page is closed.
    }
  }, [])

  return { theme, toggleTheme }
}
