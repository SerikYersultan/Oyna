import { t, tf } from '../../shared/i18n'
import { PageLinks } from '../operations/Controls'
import type { Page } from '../community/types'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../../shared/api'
import { Feedback } from '../../shared/Feedback'
import { Field, RequestError } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import type { User } from '../accounts/Session'
import type { OwnedFacility, Status } from '../facilities/types'
import { BusinessLayout, ReviewStatus } from './Business'

type Owner = User & { owner_status: Status; review_reason: string; is_active: boolean }
type Venue = OwnedFacility & { owner: Owner }
type Target = { id: string; label: string; status: Status }

function DecisionForm({ target, resource, cancel, done }: {
  target: Target; resource: 'owners' | 'facilities'; cancel: () => void; done: () => void
}) {
  const [decision, setDecision] = useState(target.status === 'APPROVED' ? 'REJECTED' : 'APPROVED')
  const [pending, setPending] = useState(false)
  const [failure, setFailure] = useState<ApiError | null>(null)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    const form = new FormData(event.currentTarget)
    setPending(true)
    setFailure(null)
    try {
      await api(`/admin/${resource}/${target.id}/decision/`, { body: { decision, reason: String(form.get('reason')) } })
      done()
    } catch (error) {
      setFailure(error instanceof ApiError ? error : new ApiError(0, { code: 'ACTION_FAILED', message: 'The decision could not be saved.' }))
    } finally {
      setPending(false)
    }
  }
  return <div className="inline-editor admin-editor">
    <h3>{t("Review")} {target.label}</h3>
    <RequestError error={failure} />
    <form onSubmit={submit}><fieldset disabled={pending} className="editor-grid" aria-label={t("Review details")}>
      <Field label={t("Decision")}>{id => <select id={id} value={decision} onChange={event => setDecision(event.currentTarget.value)}>
        <option value="APPROVED">{t("Approve")}</option><option value="REJECTED">{t("Reject")}</option>
      </select>}</Field>
      <div className="span-all"><Field label={decision === 'REJECTED' ? t("Reason for rejection") : t("Reason (optional)")}>{id => <textarea id={id} name="reason" maxLength={500} required={decision === 'REJECTED'} rows={2} />}</Field></div>
      <div className="span-all action-row">
        <button type="submit" className="button button-primary">{pending ? t("Saving…") : t("Confirm decision")}</button>
        <button type="button" className="button button-outline" onClick={cancel}>{t("Cancel")}</button>
      </div>
    </fieldset></form>
  </div>
}

function AdminContent({ resource }: { resource: 'owners' | 'facilities' }) {
  const [query, setQuery] = useSearchParams()
  const filter = query.get('status') ?? ''
  const filters = new URLSearchParams({ page_size: '20' })
  if (filter) filters.set('state', filter)
  for (const key of ['q', 'page']) { const value = query.get(key); if (value) filters.set(key, value) }
  const { result, retry } = useResource<Page<Owner | Venue>>(`/admin/records/${resource}/?${filters}`)
  const [target, setTarget] = useState<Target | null>(null)
  const [notice, setNotice] = useState('')
  return <>
    <div className="page-intro business-intro"><span className="eyebrow">{t("OYNA / ADMIN")}</span><h1>{resource === 'owners' ? t("Owner verification") : t("Facility verification")}</h1>
      <p className="muted">{resource === 'owners' ? t("Review venue owner accounts before they can publish times.") : t("Review venue listings before they appear in the public catalog.")}</p></div>
    <section className="surface workspace-panel">
      <div className="section-heading admin-heading">
        <h2>{t("Review queue")}</h2>
        <Field label={t("Verification status")}>{id => <select id={id} value={filter} onChange={event => {
          setQuery(old => { old.delete('page'); if (event.currentTarget.value) old.set('status', event.currentTarget.value); else old.delete('status'); return old })
          setTarget(null)
        }}><option value="">{t("All statuses")}</option><option value="PENDING">{t("Pending review")}</option><option value="APPROVED">{t("Approved")}</option><option value="REJECTED">{t("Rejected")}</option></select>}</Field>
      </div>
      <form className="ops-filters admin-queue-filter" key={query.get('q') ?? ''} onSubmit={event => {
        event.preventDefault()
        const next = new URLSearchParams(query)
        next.delete('page')
        const value = String(new FormData(event.currentTarget).get('q') ?? '').trim()
        if (value) next.set('q', value)
        else next.delete('q')
        setQuery(next)
      }}>
        <Field label={t("Search records")}>{id => <input id={id} name="q" defaultValue={query.get('q') ?? ''} maxLength={120} />}</Field>
        <button type="submit" className="button button-outline">{t("Search")}</button>
      </form>
      {notice && <p className="message" role="status">{t(notice)}</p>}
      {target && <DecisionForm key={target.id} target={target} resource={resource} cancel={() => setTarget(null)} done={() => {
        setTarget(null); setNotice('Verification decision saved.'); retry()
      }} />}
      {result.status === 'loading' && <p role="status">{t("Loading verification records…")}</p>}
      {result.status === 'error' && <Feedback title={t("Could not load review queue")} error>
        <p>{result.error.message}</p><button className="button button-outline" onClick={retry}>{t("Try again")}</button>
      </Feedback>}
      {result.status === 'ready' && (result.data.results.length === 0 ? <p className="schedule-notice muted">{t("No records match this status.")}</p> :
        <div className="table-region" tabIndex={0} role="region" aria-label={t("Verification queue")}>
          <table><thead><tr><th scope="col">{resource === 'owners' ? t("Owner") : t("Facility")}</th><th scope="col">{t("Verification")}</th><th scope="col">{t("Action")}</th></tr></thead>
            <tbody>{result.data.results.map(item => {
              const isVenue = 'owner' in item
              const label = isVenue ? item.name : item.display_name
              const status = isVenue ? item.verification_status : item.owner_status
              return <tr key={item.id}>
                <th scope="row">{label}<small>{isVenue ? item.owner.email : item.email}</small>{isVenue && <small>{item.address} · {t(item.city.name)}</small>}</th>
                <td><ReviewStatus status={status} />{item.review_reason && <small>{item.review_reason}</small>}
                  {isVenue && item.owner.owner_status !== 'APPROVED' && <small>{t("Owner approval required")}</small>}</td>
                <td><button className="button button-outline" type="button" aria-label={tf("Review {0}", label)} onClick={() => { setNotice(''); setTarget({ id: item.id, label, status }) }}>{t("Review")}</button>
                  {isVenue && status === 'APPROVED' && item.is_active && item.owner.is_active && item.owner.owner_status === 'APPROVED' &&
                    <Link className="text-link table-link" to={`/facilities/${item.id}`}>{t("Public listing")}</Link>}</td>
              </tr>
            })}</tbody>
          </table>
        </div>)}
      {result.status === 'ready' && <PageLinks value={result.data} query={query} />}
    </section>
  </>
}

export function AdminPage() {
  const { pathname } = useLocation()
  const resource = pathname === '/admin/facilities' ? 'facilities' : 'owners'
  return <BusinessLayout role="ADMIN"><AdminContent key={resource} resource={resource} /></BusinessLayout>
}
