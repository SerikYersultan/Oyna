import { t } from './i18n'
import { useRef, useState } from 'react'
import { api, ApiError } from './api'

export function useMutation() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [notice, setNotice] = useState('')
  const lock = useRef(false)
  const key = useRef<{ signature: string; value: string } | null>(null)

  async function submit<T>(path: string, body: object | undefined, options: {
    method?: 'POST' | 'PUT' | 'PATCH' | 'DELETE'
    idempotent?: boolean
    notice?: string
  } = {}): Promise<{ data: T } | undefined> {
    if (lock.current) return
    lock.current = true
    const signature = JSON.stringify([path, body])
    if (options.idempotent && key.current?.signature !== signature) {
      key.current = { signature, value: crypto.randomUUID() }
    }
    setBusy(true)
    setError(null)
    setNotice('')
    try {
      const data = await api<T>(path, {
        body, method: options.method, idempotencyKey: options.idempotent ? key.current?.value : undefined,
      })
      key.current = null
      setNotice(t(options.notice ?? ''))
      return { data }
    } catch (failure) {
      if (!(failure instanceof ApiError)) throw failure
      setError(failure)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }
  return { submit, busy, error, notice }
}
