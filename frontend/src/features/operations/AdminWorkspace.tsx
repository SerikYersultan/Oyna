import { useState } from 'react'
import { Link, Navigate, useParams, useSearchParams } from 'react-router-dom'
import { money } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { Field, RequestError } from '../../shared/Form'
import { dateTime, t } from '../../shared/i18n'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { BusinessLayout } from '../business/Business'
import type { Page } from '../community/types'
import { OpsDialog, PageLinks, StatusPill, statusName } from './Controls'

type Row = {
  id: string; display_name?: string; email?: string; role?: string; active?: boolean; owner_status?: string | null
  joined_at?: string; facility?: string; player?: string | null; type?: string; status?: string; total_price_kzt?: number
  starts_at?: string; ends_at?: string; cancelled_at?: string | null; rating?: number; text?: string; author?: string
  state?: string; reason?: string; resolution?: string; reporter?: string; review_id?: string; facility_id?: string
  created_at?: string; resolved_at?: string | null; amount_kzt?: number; events?: { kind: string; at: string }[]
  actor?: string; action?: string; target_id?: string; target_type?: string; previous?: string; current?: string
}
const sections = {
  users: { title: 'User management', statuses: ['active', 'suspended'] },
  bookings: { title: 'Booking inspection', statuses: ['CONFIRMED', 'CANCELLED'] },
  reviews: { title: 'Review moderation', statuses: ['VISIBLE', 'HIDDEN', 'REMOVED'] },
  reports: { title: 'Complaints and reports', statuses: ['OPEN', 'RESOLVED', 'DISMISSED'] },
  'match-payments': { title: 'Match mock payments', statuses: ['PENDING', 'SUCCESS', 'FAILED', 'REFUNDED'] },
  'split-payments': { title: 'Split mock payments', statuses: ['OUTSTANDING', 'PENDING', 'PAID', 'FAILED', 'REFUNDED', 'VOID'] },
  audit: { title: 'Audit log', statuses: [] },
}
type Section = keyof typeof sections

const overview = [
  ['users', 'Registered accounts', '/admin/users'], ['active_users', 'Active accounts', '/admin/users?state=active'],
  ['public_facilities', 'Published facilities', '/admin/facilities?status=APPROVED'],
  ['bookings', 'Booking records', '/admin/bookings'], ['matches', 'Published match records', '/admin/analytics'],
  ['pending_owners', 'Owner approvals pending', '/admin/owners?status=PENDING'],
  ['pending_facilities', 'Facility approvals pending', '/admin/facilities?status=PENDING'],
  ['open_reports', 'Open reports', '/admin/reports?state=OPEN'], ['visible_reviews', 'Visible reviews', '/admin/reviews?state=VISIBLE'],
]
export function AdminOverviewPage() {
  return <BusinessLayout role="ADMIN"><Overview /></BusinessLayout>
}

function Overview() {
  const resource = useResource<Record<string, number>>('/admin/overview/')
  return <>
    <div className="business-intro ops-heading"><span className="eyebrow">{t("OYNA ADMIN")}</span><h1>{t('Platform overview')}</h1>
      <p>{t('Review account activity, venue approvals and moderation queues.')}</p></div>
    <ResourcePanel resource={resource} label={t('platform statistics')}>{data => <div className="insight-grid">
      {overview.map(([key, label, href]) => <Link className="surface insight-kpi admin-kpi" to={href} key={key}>
        <span>{t(label)}</span><strong>{data[key]}</strong><span className="text-link">{t('View records')} <span aria-hidden="true">↗</span></span>
      </Link>)}
    </div>}</ResourcePanel>
    <section className="surface ops-panel"><div className="ops-heading"><h2>{t('Operations')}</h2><p>{t('Business history is retained for every moderation decision.')}</p></div>
      <div className="action-row"><Link className="button button-outline" to="/admin/analytics">{t('Platform analytics')}</Link>
        <Link className="button button-outline" to="/admin/audit">{t('Audit log')}</Link></div></section>
  </>
}

function RowDescription({ entry, type }: { entry: Row; type: Section }) {
  if (type === 'users') return <><strong>{entry.display_name}</strong><small>{entry.email}</small></>
  if (type === 'reviews') return <><strong>{entry.facility}</strong><small>{entry.author} · {entry.rating} / 5</small></>
  if (type === 'reports') return <><strong>{entry.facility}</strong><small>{entry.reporter}</small></>
  if (type === 'audit') return <><strong>{statusName(entry.action ?? '')}</strong><small>{entry.actor} · {statusName(entry.target_type ?? '')}</small></>
  return <><strong>{entry.facility}</strong><small>{entry.player ?? t('Confirmed group')}{entry.type ? ` · ${statusName(entry.type)}` : ''}</small></>
}

function Details({ entry, type }: { entry: Row; type: Section }) {
  return <details className="ops-disclosure"><summary>{t('Details')}</summary>
    <dl className="ops-record-details">
      <div><dt>{t('Reference')}</dt><dd>{entry.id}</dd></div>
      {(entry.created_at || entry.joined_at || entry.starts_at) && <div><dt>{t('Date')}</dt><dd>{dateTime((entry.created_at || entry.joined_at || entry.starts_at)!)}</dd></div>}
      {entry.ends_at && <div><dt>{t('Ends')}</dt><dd>{dateTime(entry.ends_at)}</dd></div>}
      {entry.cancelled_at && <div><dt>{t('Cancelled')}</dt><dd>{dateTime(entry.cancelled_at)}</dd></div>}
      {entry.role && <div><dt>{t('Role')}</dt><dd>{statusName(entry.role)}</dd></div>}
      {entry.owner_status && <div><dt>{t('Owner verification')}</dt><dd>{statusName(entry.owner_status)}</dd></div>}
      {entry.text && <div><dt>{t('Review text')}</dt><dd className="preserve-lines">{entry.text}</dd></div>}
      {entry.reason && <div><dt>{t('Reason')}</dt><dd className="preserve-lines">{entry.reason}</dd></div>}
      {entry.resolution && <div><dt>{t('Resolution')}</dt><dd className="preserve-lines">{entry.resolution}</dd></div>}
      {entry.target_id && <div><dt>{t('Target')}</dt><dd>{entry.target_id}</dd></div>}
      {entry.previous && <div><dt>{t('Previous state')}</dt><dd>{statusName(entry.previous)}</dd></div>}
      {entry.current && <div><dt>{t('New state')}</dt><dd>{statusName(entry.current)}</dd></div>}
      {entry.events && <div><dt>{t('Mock events')}</dt><dd>{entry.events.length ? entry.events.map((event, index) =>
        <span className="record-event" key={index}>{statusName(event.kind)} · {dateTime(event.at)}</span>) : t('No recorded events')}</dd></div>}
      {type === 'reports' && <div><dt>{t('Target')}</dt><dd>{entry.review_id ? <Link className="text-link" to={`/admin/reviews?target=${entry.review_id}`}>{t('Review record')}</Link> :
        <Link className="text-link" to={`/admin/facilities?q=${encodeURIComponent(entry.facility ?? '')}`}>{t('Facility queue')}</Link>}</dd></div>}
    </dl>
  </details>
}

function ConfirmDecision({ record, type, close, done }: { record: Row; type: Section; close: () => void; done: () => void }) {
  const mutation = useMutation()
  const user = type === 'users'
  const options = type === 'reviews' ? ['HIDDEN', 'VISIBLE', 'REMOVED'] : ['RESOLVED', 'DISMISSED']
  const title = user ? record.active ? 'Suspend account?' : 'Reactivate account?' : type === 'reviews' ? 'Confirm review decision' : 'Confirm report decision'
  return <OpsDialog title={t(title)} close={close} pending={mutation.busy}>
    <form onSubmit={async event => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      const data = user ? { active: !record.active } : { state: String(form.get('state')) }
      const result = await mutation.submit(`/admin/${type}/${record.id}/${user ? 'state' : 'decision'}/`,
        { ...data, confirmed: form.has('confirm'), reason: String(form.get('reason')) })
      if (result) done()
    }}>
      <p className="muted">{user ? record.display_name : record.facility}</p>
      {user && record.active && <p>{t('Existing reservations and financial history are preserved. Sessions are revoked.')}</p>}
      {!user && <Field label={t("Decision")}>{id => <select id={id} name="state" defaultValue="" required>
        <option disabled value="">{t('Choose a decision')}</option>
        {options.filter(option => option !== record.state).map(option => <option key={option} value={option}>{statusName(option)}</option>)}
      </select>}</Field>}
      <Field label={t("Reason")}>{id => <textarea id={id} name="reason" required minLength={3} maxLength={500} rows={3} />}</Field>
      <label className="check-row"><input type="checkbox" required name="confirm" />{t('I confirm this action')}</label>
      <RequestError error={mutation.error} />
      <div className="action-row dialog-actions"><button className="button button-outline" type="button" data-dialog-initial onClick={close}>{t('Cancel')}</button>
        <button className={`button ${user && record.active ? 'button-danger' : 'button-primary'}`} type="submit" disabled={mutation.busy}>{t('Confirm action')}</button></div>
    </form>
  </OpsDialog>
}

function RecordTable({ type }: { type: Section }) {
  const [query, setQuery] = useSearchParams()
  const [action, setAction] = useState<Row | null>(null)
  const [notice, setNotice] = useState('')
  const path = type === 'users' ? '/admin/users/' : `/admin/records/${type}/`
  const resource = useResource<Page<Row>>(path + '?' + query)
  const section = sections[type]
  return <>
    <div className="business-intro ops-heading"><span className="eyebrow">{t("OYNA ADMIN")}</span><h1>{t(section.title)}</h1>
      {type.endsWith('payments') && <p>{t('Simulated event volume. No real money was processed.')}</p>}</div>
    <form className="surface ops-filters" key={query.toString()} onSubmit={event => {
      event.preventDefault()
      const values = new URLSearchParams()
      for (const [key, value] of new FormData(event.currentTarget)) if (String(value).trim()) values.set(key, String(value).trim())
      setQuery(values)
    }}>
      <Field label={t("Search records")}>{id => <input id={id} name="q" maxLength={120} defaultValue={query.get('q') ?? ''} />}</Field>
      {section.statuses.length > 0 && <Field label={t("Status")}>{id => <select name="state" id={id} defaultValue={query.get('state') ?? ''}>
        <option value="">{t('All statuses')}</option>{section.statuses.map(value => <option key={value} value={value}>{statusName(value)}</option>)}
      </select>}</Field>}
      {type === 'users' && <Field label={t("Role")}>{id => <select name="role" id={id} defaultValue={query.get('role') ?? ''}>
        <option value="">{t('All roles')}</option>{['PLAYER', 'OWNER', 'ADMIN'].map(value => <option key={value} value={value}>{statusName(value)}</option>)}
      </select>}</Field>}
      <button className="button button-primary" type="submit">{t('Apply filters')}</button>
      <button className="button button-outline" type="button" onClick={() => setQuery({})}>{t('Reset filters')}</button>
    </form>
    {notice && <p className="message" role="status">{t(notice)}</p>}
    <ResourcePanel resource={resource} label={t('records')}>{data => data.results.length ? <>
      <div className="surface table-region ops-record-table" tabIndex={0} role="region" aria-label={t(section.title)}>
        <table><thead><tr>{['Record', 'Status', 'Details', 'Action'].map(title => <th key={title} scope="col">{t(title)}</th>)}</tr></thead>
          <tbody>{data.results.map(row => {
            const status = type === 'users' ? row.active ? 'ACTIVE' : 'SUSPENDED' : row.state || row.status || row.current
            const editable = (type === 'users' && row.role !== 'ADMIN') || (type === 'reviews' && row.state !== 'REMOVED') ||
              (type === 'reports' && row.state === 'OPEN')
            const amount = row.amount_kzt ?? row.total_price_kzt
            return <tr key={row.id}>
              <th scope="row"><RowDescription entry={row} type={type} /></th>
              <td>{status && <StatusPill value={status} />}{amount !== undefined && <small>{money(amount)}</small>}</td>
              <td><Details entry={row} type={type} /></td>
              <td>{editable ? <button className="button button-outline" onClick={() => setAction(row)}>{t(type === 'users' ?
                row.active ? 'Suspend' : 'Reactivate' : type === 'reviews' ? 'Moderate' : 'Resolve')}</button> : '—'}</td>
            </tr>
          })}</tbody>
        </table>
      </div><PageLinks value={data} query={query} />
    </> : <Feedback title={t('No records match these filters')} />}</ResourcePanel>
    {action && <ConfirmDecision record={action} type={type} close={() => setAction(null)} done={() => {
      setAction(null); setNotice(t('Decision saved.')); resource.retry()
    }} />}
  </>
}

export function AdminRecordsPage() {
  const { segment } = useParams()
  if (!segment || !Object.hasOwn(sections, segment)) return <Navigate to="/admin" replace />
  return <BusinessLayout role="ADMIN"><RecordTable key={segment} type={segment as Section} /></BusinessLayout>
}
