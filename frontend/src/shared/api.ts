import { localizedError } from './i18n'

type ErrorDetails = {
  code: string
  message: string
  fields?: Record<string, string[]>
}

export class ApiError extends Error {
  readonly code: string
  readonly fields: Record<string, string[]>

  constructor(readonly status: number, details: ErrorDetails) {
    super(localizedError(details.message, details.code))
    this.code = details.code
    this.fields = details.fields ?? {}
  }
}

export async function api<T>(
  path: string,
  options: { body?: object; signal?: AbortSignal; method?: "POST" | "PUT" | "PATCH" | "DELETE"; idempotencyKey?: string } = {},
): Promise<T> {
  const { body, signal, idempotencyKey, method = body === undefined ? "GET" : "POST" } = options
  let response: Response
  try {
    const headers = new Headers({ Accept: 'application/json' })
    if (method !== "GET") {
      // Fetch a fresh masked token so a session rotation in any tab is respected.
      const { csrfToken } = await api<{ csrfToken: string }>('/auth/csrf/', { signal })
      headers.set('X-CSRFToken', csrfToken)
      if (body !== undefined) headers.set('Content-Type', 'application/json')
      if (idempotencyKey) headers.set('Idempotency-Key', idempotencyKey)
    }
    response = await fetch('/api/v1' + path, {
      credentials: 'same-origin',
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
  } catch (error) {
    if (signal?.aborted || error instanceof ApiError) throw error
    throw new ApiError(0, { code: 'NETWORK_ERROR', message: 'Could not connect to Oyna. Check your connection and try again.' })
  }

  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (signal?.aborted) signal.throwIfAborted()
  if (!response.ok || data === null) {
    const limitError: Record<number, ErrorDetails> = {
      413: { code: 'REQUEST_TOO_LARGE', message: 'This request is too large.' },
      429: { code: 'RATE_LIMITED', message: 'Too many requests. Try again shortly.' },
    }
    const error = (data?.error as ErrorDetails | undefined) ?? limitError[response.status]
    throw new ApiError(response.status, error ?? {
      code: 'SERVICE_UNAVAILABLE',
      message: 'Oyna could not complete your request. Try again shortly.',
    })
  }
  return data as T
}
