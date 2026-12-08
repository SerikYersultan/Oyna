import { useEffect, useState } from 'react'
import { api, ApiError } from './api'

type Result<T> =
  | { status: 'loading' }
  | { status: 'ready'; data: T }
  | { status: 'error'; error: ApiError }

export function useResource<T>(path: string | null, pollMs = 0) {
  const [revision, setRevision] = useState(0)
  const [entry, setEntry] = useState<{ path: string; revision: number; result: Result<T> }>()
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    const refresh = () => api<T>(path, { signal: controller.signal }).then(
      (data) => { if (!controller.signal.aborted) setEntry({ path, revision, result: { status: 'ready', data } }) },
      (error: ApiError) => { if (!controller.signal.aborted) setEntry({ path, revision, result: { status: 'error', error } }) },
    )
    void refresh()
    const timer = pollMs ? window.setInterval(refresh, pollMs) : undefined
    return () => { controller.abort(); window.clearInterval(timer) }
  }, [path, pollMs, revision])
  const result: Result<T> = entry?.path === path && entry.revision === revision ? entry.result : { status: 'loading' }
  return { result, retry: () => setRevision((value) => value + 1) }
}
