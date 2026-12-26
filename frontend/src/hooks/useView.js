'use client'

import { useSyncExternalStore } from 'react'

export const VIEWS = ['dashboard', 'live', 'dataset']

function subscribe(onChange) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

/** The view is part of the address (/#live), so links, reload and Back work. */
export function useView() {
  const hash = useSyncExternalStore(
    subscribe,
    () => window.location.hash.slice(1),
    () => '',
  )
  return VIEWS.includes(hash) ? hash : 'dashboard'
}
