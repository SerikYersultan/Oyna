import { t, validateMessage } from './i18n'
import { useId } from 'react'
import type { ReactNode } from 'react'
import type { ApiError } from './api'

export function Field({ label, children, help }: { label: string; children: (id: string) => ReactNode; help?: string }) {
  const id = useId()
  return <div className="field"><label htmlFor={id}>{t(label)}</label>{children(id)}{help && <p className="field-hint">{t(help)}</p>}</div>
}

function errorMessages(value: unknown): string[] {
  if (typeof value === 'string') return [validateMessage(value)]
  if (Array.isArray(value)) return value.flatMap(errorMessages)
  if (value && typeof value === 'object') return Object.values(value).flatMap(errorMessages)
  return []
}

export function RequestError({ error }: { error: ApiError | null }) {
  if (!error) return null
  const fields = [...new Set(errorMessages(error.fields))]
  return <div className="message message-error" role="alert">
    <strong>{error.message}</strong>
    {fields.length > 0 && <ul className="list-disc pl-5">{fields.map((field, index) => <li key={index}>{field}</li>)}</ul>}
  </div>
}
