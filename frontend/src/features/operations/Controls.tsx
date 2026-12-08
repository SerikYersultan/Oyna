import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { language, t } from '../../shared/i18n'
import type { Page } from '../community/types'

export function PageLinks({ value, query }: { value: Pick<Page<unknown>, 'next' | 'previous'>; query: URLSearchParams }) {
  if (!value.next && !value.previous) return null
  const page = Number(query.get('page') || '1')
  const link = (target: number) => { const next = new URLSearchParams(query); next.set('page', String(target)); return '?' + next }
  return <nav className="pagination" aria-label={t('Result pages')}>
    {value.previous && <Link to={link(page - 1)} className="button button-outline">{t('Previous')}</Link>}
    <span>{t('Page')} {page}</span>
    {value.next && <Link to={link(page + 1)} className="button button-outline">{t('Next')}</Link>}
  </nav>
}

export function OpsDialog({ title, children, close, pending }: { title: string; children: ReactNode; close: () => void; pending: boolean }) {
  const node = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = node.current
    const trigger = document.activeElement
    dialog?.showModal()
    dialog?.querySelector<HTMLElement>('[data-dialog-initial]')?.focus()
    return () => {
      dialog?.close()
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus({ preventScroll: true })
    }
  }, [])
  return <dialog ref={node} className="booking-dialog ops-dialog" aria-labelledby={titleId} onCancel={event => {
    event.preventDefault()
    if (!pending) close()
  }}><h2 id={titleId}>{title}</h2>{children}</dialog>
}

export const statusName = (status: string) => status === 'OPEN' && language() !== 'en' ? t('Open state') : t(status.toLowerCase().replaceAll('_', ' ').replace(/^./, char => char.toUpperCase()))

export function StatusPill({ value }: { value: string }) {
  const warning = ['PENDING', 'PENDING_PAYMENT', 'OPEN', 'HIDDEN'].includes(value)
  const negative = ['SUSPENDED', 'REMOVED', 'REJECTED', 'CANCELLED', 'FAILED', 'EXPIRED'].includes(value)
  return <span className={`pill ${warning ? 'pill-pending' : negative ? 'pill-rejected' : ''}`}>{statusName(value)}</span>
}
