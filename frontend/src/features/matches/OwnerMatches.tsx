import { t } from '../../shared/i18n'
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { almatyToday, localTime, shiftDay, utcFromLocal } from '../../shared/almaty'
import { api, ApiError } from '../../shared/api'
import { Feedback } from '../../shared/Feedback'
import { Field, RequestError } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { BookingSkeleton, BookingTime } from '../bookings/BookingUI'
import { BusinessLayout } from '../business/Business'
import type { Calendar, OwnedFacility } from '../facilities/types'
import { MatchBadge, MatchCutoff, MatchPagination, SandboxNotice } from './MatchUI'
import type { Match, ResultPage } from './types'

function PublishForm({ venues, published }: { venues: OwnedFacility[]; published: (match: Match) => void }) {
  const [venue, setVenue] = useState(venues[0]?.id ?? '')
  const [day, setDay] = useState(() => shiftDay(almatyToday(), 1))
  const [error, setError] = useState<ApiError | null>(null)
  const [pending, setPending] = useState(false)
  const busy = useRef(false)
  const lastRequest = useRef<{ payload: string; key: string } | null>(null)
  const schedule = useResource<Calendar>(venue && day ? `/facilities/${venue}/availability/?date=${day}` : null)
  const slots = schedule.result.status === 'ready' ? schedule.result.data.slots.filter(slot => slot.bookable && slot.duration_minutes === 60) : []

  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy.current) return
    const form = new FormData(event.currentTarget)
    busy.current = true
    setPending(true)
    setError(null)
    try {
      const title = String(form.get('title')).trim()
      const body = {
        ...(title ? { title } : {}), slot_id: String(form.get('slot')),
        cutoff_at: utcFromLocal(String(form.get('cutoff_day')), String(form.get('cutoff_time'))),
        total_price_kzt: Number(form.get('total')),
      }
      const payload = JSON.stringify(body)
      if (lastRequest.current?.payload !== payload) lastRequest.current = { payload, key: crypto.randomUUID() }
      const match = await api<Match>('/owner/matches/', { body, idempotencyKey: lastRequest.current.key })
      lastRequest.current = null
      published(match)
      schedule.retry()
    } catch (error) {
      const failure = error instanceof ApiError ? error : new ApiError(400, { code: 'INVALID_FORM', message: 'Check your date and cutoff.' })
      setError(failure)
      if (failure.code === 'SLOT_CONFLICT') schedule.retry()
    } finally {
      busy.current = false
      setPending(false)
    }
  }

  if (!venues.length) return <Feedback title={t("No approved football facilities")}>
    <p>{t("A verified football venue with a published 60-minute slot is required.")}</p>
    <Link className="button button-outline" to="/owner/facilities">{t("Manage facilities")}</Link>
  </Feedback>
  return <section className="surface workspace-panel match-publish">
    <h2>{t("Publish an open match")}</h2><p className="muted">{t("Football · 60 minutes · 10 players · Almaty time")}</p>
    <RequestError error={error} />
    <form onSubmit={publish}><fieldset className="editor-grid" disabled={pending} aria-label={t("Match publication")}>
      <Field label={t("Match title (optional)")}>{id => <input id={id} name="title" maxLength={100} />}</Field>
      <Field label={t("Facility")}>{id => <select id={id} value={venue} onChange={event => setVenue(event.currentTarget.value)}>
        {venues.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>}</Field>
      <Field label={t("Kickoff date")}>{id => <input id={id} type="date" value={day} min={almatyToday()} required onChange={event => setDay(event.currentTarget.value)} />}</Field>
      <Field label={t("Available slot")}>{id => <select id={id} name="slot" key={venue + day + String(slots.length)} required>
        <option value="">{t("Select a 60-minute slot")}</option>
        {slots.map(slot => <option key={slot.id} value={slot.id}>{localTime(slot.starts_at)}–{localTime(slot.ends_at)}</option>)}
      </select>}</Field>
      {venue && day && schedule.result.status === 'loading' && <p className="span-all muted" role="status">{t("Loading slots…")}</p>}
      {schedule.result.status === 'ready' && !slots.length && <p className="span-all muted">{t("No available 60-minute slots for this date.")} <Link className="text-link" to={`/owner/calendar?facility=${venue}&date=${day}`}>{t("Open calendar")}</Link></p>}
      {schedule.result.status === 'error' && <button type="button" className="button button-outline span-all" onClick={schedule.retry}>{t("Retry slot lookup")}</button>}
      <Field label={t("Cutoff date")}>{id => <input id={id} name="cutoff_day" type="date" min={almatyToday()} max={day || undefined} defaultValue={day} required key={day} />}</Field>
      <Field label={t("Cutoff time")}>{id => <input id={id} name="cutoff_time" type="time" required />}</Field>
      <Field label={t("Match total (₸)")} help={t("The total must divide evenly across ten players.")}>{id => <input id={id} name="total" type="number" min="10" max="2147483640" step="10" defaultValue="10000" required />}</Field>
      <div className="span-all"><button className="button button-primary" type="submit" disabled={!slots.length}>{pending ? t("Publishing…") : t("Publish match")}</button></div>
    </fieldset></form>
  </section>
}

function OwnerMatchContent() {
  const { session } = useSession()
  const approved = session.status === 'authenticated' && session.user.owner_status === 'APPROVED'
  const [params, setParams] = useSearchParams()
  const matches = useResource<ResultPage<Match>>(approved ? `/owner/matches/?${params}` : null)
  const facilities = useResource<OwnedFacility[]>(approved ? '/owner/facilities/' : null)
  const [notice, setNotice] = useState<Match | null>(null)
  if (!approved) return <Feedback title={t("Owner verification required")}><p>{t("Approved owners can publish open matches.")}</p></Feedback>
  return <>
    <div className="page-intro business-intro"><span className="eyebrow">{t("OYNA / BUSINESS")}</span><h1>{t("Open match management")}</h1><p className="muted">{t("Publish fixtures and track held and paid places at your facilities.")}</p></div>
    <SandboxNotice />
    {notice && <p className="message" role="status">{t("Match published. Its slot is now held.")} <Link className="text-link" to={`/matches/${notice.id}`}>{t("View match")}</Link></p>}
    {facilities.result.status === 'ready' && <PublishForm venues={facilities.result.data.filter(venue => venue.is_active &&
      venue.verification_status === 'APPROVED' && venue.sports.some(sport => sport.slug === 'football'))} published={match => {
        setNotice(match); matches.retry()
      }} />}
    {facilities.result.status === 'loading' && <BookingSkeleton label={t("Loading football facilities…")} compact />}
    {facilities.result.status === 'error' && <Feedback title={t("Could not load your facilities")} error><button className="button button-outline" onClick={facilities.retry}>{t("Try again")}</button></Feedback>}
    <section className="surface workspace-panel">
      <div className="section-heading"><h2>{t("Your matches")}</h2>
        <Field label={t("Match status")}>{id => <select id={id} value={params.get('status') ?? ''} onChange={event => setParams(event.currentTarget.value ? { status: event.currentTarget.value } : {})}>
          <option value="">{t("All statuses")}</option><option value="OPEN">{t("Open")}</option><option value="CONFIRMED">{t("Confirmed")}</option><option value="EXPIRED">{t("Expired")}</option>
        </select>}</Field>
      </div>
      {matches.result.status === 'loading' && <BookingSkeleton label={t("Loading owner matches…")} compact />}
      {matches.result.status === 'error' && <Feedback title={t("Could not load your matches")} error><button className="button button-outline" onClick={matches.retry}>{t("Try again")}</button></Feedback>}
      {matches.result.status === 'ready' && (matches.result.data.results.length ? <>
        <div className="table-region" role="region" aria-label={t("Owner matches table")} tabIndex={0}>
          <table><thead><tr><th scope="col">{t("Match")}</th><th scope="col">{t("Kickoff and cutoff")}</th><th scope="col">{t("Places")}</th><th scope="col">{t("Status")}</th></tr></thead>
            <tbody>{matches.result.data.results.map(match => <tr key={match.id}>
              <th scope="row"><Link className="text-link" to={`/matches/${match.id}`}>{match.title}</Link><small>{match.facility_name}</small></th>
              <td><BookingTime slot={match} /><small>{t("Cutoff ·")} <MatchCutoff instant={match.cutoff_at} /></small></td>
              <td>{match.held_count}{t("/10 held ·")} {match.paid_count}{t("/10 paid")}</td>
              <td><MatchBadge status={match.status} />{match.needs_review && <small>{t("Hold requires review")}</small>}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <MatchPagination page={matches.result.data} params={params} />
      </> : <p className="schedule-notice muted">{t("No matches in this view.")}</p>)}
    </section>
  </>
}

export function OwnerMatchesPage() {
  return <BusinessLayout role="OWNER"><OwnerMatchContent /></BusinessLayout>
}
