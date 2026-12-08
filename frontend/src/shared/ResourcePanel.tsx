import { t, tf } from './i18n'
import type { ReactNode } from 'react'
import { BookingSkeleton } from '../features/bookings/BookingUI'
import { Feedback } from './Feedback'
import type { useResource } from './useResource'

export function ResourcePanel<T>({ resource, label, children }: {
  resource: ReturnType<typeof useResource<T>>
  label: string
  children: (data: T) => ReactNode
}) {
  const { result, retry } = resource
  if (result.status === 'loading') return <BookingSkeleton label={tf("Loading {0}…", t(label))} compact />
  if (result.status === 'error') return <Feedback title={result.error.status === 404 ? t("Page unavailable") : tf("Could not load {0}", t(label))} error>
    <p>{result.error.message}</p>
    <button className="button button-outline" onClick={retry}>{t("Try again")}</button>
  </Feedback>
  return children(result.data)
}
