import { useState } from 'react'
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom'
import { Feedback } from '../../shared/Feedback'
import { RequestError } from '../../shared/Form'
import { dateTime, t } from '../../shared/i18n'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import type { Page } from '../community/types'
import { PageLinks, statusName } from './Controls'
import { refreshBell } from './InboxLink'

type Notice = { id: string; title: string; detail: string; kind: string; location: string; created_at: string; read_at: string | null }
type Inbox = Page<Notice> & { unread_count: number }
type Preferences = { kinds: string[]; disabled_kinds: string[] }
const names: Record<string, string> = {
  BOOKING_CONFIRMED: 'Booking confirmed', BOOKING_CANCELLED: 'Booking cancelled', BOOKING_REMINDER: 'Upcoming reservation',
  MATCH_CONFIRMED: 'Open match confirmed', MATCH_EXPIRED: 'Open match expired', MOCK_SUCCESS: 'Mock payment successful',
  MOCK_FAILED: 'Mock payment failed', MOCK_REFUND: 'Mock refund recorded', TEAM_INVITED: 'Team invitation',
  APPLICATION_DECIDED: 'Team application decision', SPLIT_INVITED: 'Split payment invitation', OWNER_DECIDED: 'Owner approval decision',
  FACILITY_DECIDED: 'Facility approval decision', REVIEW_MODERATED: 'Review moderation',
}
function InboxEditor({ initial }: { initial: Preferences }) {
  const [disabled, setDisabled] = useState(initial.disabled_kinds)
  const mutation = useMutation()
  return <form className="surface ops-panel" onSubmit={async event => {
    event.preventDefault()
    await mutation.submit<Preferences>('/notifications/preferences/', { disabled_kinds: disabled },
      { method: 'PUT', notice: t('Notification preferences saved.') })
  }}>
    <div className="ops-heading"><h2>{t('Notification preferences')}</h2>
      <p>{t('Choose which future events appear in your inbox.')}</p></div>
    <fieldset className="notice-settings" disabled={mutation.busy}>
      <legend className="sr-only">{t('Notification types')}</legend>
      {initial.kinds.map(kind => <label key={kind} className="check-row">
        <input type="checkbox" checked={!disabled.includes(kind)} onChange={event => {
          setDisabled(previous => event.target.checked ? previous.filter(item => item !== kind) : [...previous, kind])
        }} />{t(names[kind] ?? kind)}</label>)}
    </fieldset>
    <RequestError error={mutation.error} />{mutation.notice && <p className="message" role="status">{mutation.notice}</p>}
    <button className="button button-primary" type="submit" disabled={mutation.busy}>{t('Save preferences')}</button>
  </form>
}

function NoticeRows({ data, refresh }: { data: Inbox; refresh: () => void }) {
  const mutation = useMutation()
  async function mark(path: string, data: object, method: 'POST' | 'PATCH') {
    const result = await mutation.submit(path, data, { method })
    if (result) { refresh(); refreshBell() }
  }
  return <section className="surface ops-panel">
    <div className="section-heading"><h2>{t('Inbox')}</h2><button className="button button-outline" disabled={mutation.busy || !data.unread_count}
      onClick={() => mark('/notifications/read-all/', {}, 'POST')}>{t('Mark all as read')}</button></div>
    <p className="muted" aria-live="polite">{data.unread_count} {t('unread')}</p>
    <RequestError error={mutation.error} />
    {!data.results.length ? <p className="ops-empty">{t('No notifications to show.')}</p> :
      <ul className="notice-list">{data.results.map(row => <li className={row.read_at ? 'notice-row' : 'notice-row notice-unread'} key={row.id}>
        <div><p className="eyebrow">{t(names[row.kind] ?? row.kind)}</p><h3>{row.kind === 'OWNER_DECIDED' || (row.kind.startsWith('MOCK_') && row.location.startsWith('/splits/')) ? t(row.title) : row.title}</h3>
          <p className="muted"><time dateTime={row.created_at}>{dateTime(row.created_at)}</time>{row.detail ? ` · ${statusName(row.detail)}` : ''}</p></div>
        <div className="action-row">
          <Link className="button button-outline" to={row.location} onClick={() => { if (!row.read_at) void mark(`/notifications/${row.id}/`, { read: true }, 'PATCH') }}>
            {t('Open')}</Link>
          <button className="text-link" onClick={() => mark(`/notifications/${row.id}/`, { read: !row.read_at }, 'PATCH')}
            disabled={mutation.busy}>{t(row.read_at ? 'Mark unread' : 'Mark read')}</button>
        </div>
      </li>)}</ul>}
  </section>
}

function InboxContent() {
  const [params] = useSearchParams()
  const view = params.get('view')
  const query = new URLSearchParams()
  if (view === 'unread') query.set('unread', '1')
  if (params.has('page')) query.set('page', params.get('page')!)
  const notices = useResource<Inbox>(view !== 'preferences' ? '/notifications/?' + query : null)
  const preferences = useResource<Preferences>(view === 'preferences' ? '/notifications/preferences/' : null)
  return <section className="booking-shell ops-page">
    <div className="booking-heading"><span className="eyebrow">{t("OYNA")}</span><h1>{t('Notifications')}</h1><p>{t('Updates about your bookings, teams and activity.')}</p></div>
    <nav className="booking-tabs" aria-label={t('Notification views')}>
      <Link to="/notifications" aria-current={!view ? 'page' : undefined}>{t('All activity')}</Link>
      <Link to="?view=unread" aria-current={view === 'unread' ? 'page' : undefined}>{t('Unread')}</Link>
      <Link to="?view=preferences" aria-current={view === 'preferences' ? 'page' : undefined}>{t('Preferences')}</Link>
    </nav>
    {view === 'preferences' ?
      <ResourcePanel label={t('preferences')} resource={preferences}>{data => <InboxEditor initial={data} />}</ResourcePanel> :
      <ResourcePanel label={t('notifications')} resource={notices}>{data => <><NoticeRows data={data} refresh={notices.retry} /><PageLinks value={data} query={params} /></>}</ResourcePanel>}
  </section>
}

export function NotificationsPage() {
  const { session, retry } = useSession()
  const location = useLocation()
  if (session.status === 'loading') return <Feedback title={t('Checking your session…')} />
  if (session.status === 'error') return <Feedback title={t('Session unavailable')} error><button className="button button-outline" onClick={retry}>{t('Try again')}</button></Feedback>
  if (session.status !== 'authenticated') return <Navigate to="/login" state={{ returnTo: location.pathname + location.search }} replace />
  return <InboxContent key={session.user.id} />
}
