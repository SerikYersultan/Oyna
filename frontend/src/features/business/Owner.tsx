import { t, tf } from '../../shared/i18n'
import type { Match, ResultPage } from '../matches/types'
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { almatyToday, calendarDay, localTime, money, utcFromLocal } from '../../shared/almaty'
import { api, ApiError } from '../../shared/api'
import { Feedback } from '../../shared/Feedback'
import { Field, RequestError } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import type { BookingPage } from '../bookings/types'
import { useSession } from '../accounts/Session'
import { DateControl, SlotStatus, SlotTime } from '../facilities/Calendar'
import type { Lookup, OwnedFacility, OwnerCalendar, OwnerSlot } from '../facilities/types'
import { BusinessLayout, ReviewStatus } from './Business'

const ownerPath = '/owner/facilities/'
function messageError(error: unknown) {
  return error instanceof ApiError ? error : new ApiError(0, { code: 'ACTION_FAILED', message: 'Check your input and try again.' })
}

function FacilityForm({ venue, done, cancel }: { venue: OwnedFacility | null; done: (message: string) => void; cancel: () => void }) {
  const cities = useResource<Lookup[]>('/cities/')
  const sports = useResource<Lookup[]>('/sports/')
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<ApiError | null>(null)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '')
    setBusy(true)
    setFailure(null)
    try {
      await api(venue ? ownerPath + venue.id + '/' : ownerPath, {
        method: venue ? 'PATCH' : 'POST',
        body: {
          name: value('name'), address: value('address'), description: value('description'),
          city_id: Number(value('city')), sport_ids: form.getAll('sport').map(Number),
          hourly_price_kzt: Number(value('price')),
          opens_at: value('opens'), closes_at: value('closes'),
          amenities: value('amenities').split(',').map(item => item.trim()).filter(Boolean),
          latitude: value('lat') || null, longitude: value('lng') || null,
          is_active: form.has('active'),
        },
      })
      done(venue ? 'Facility details saved.' : 'Facility draft created for review.')
    } catch (error) {
      setFailure(messageError(error))
    } finally {
      setBusy(false)
    }
  }
  const lookupError = cities.result.status === 'error' || sports.result.status === 'error'
  const cityOptions = cities.result.status === 'ready' ? cities.result.data : null
  const sportOptions = sports.result.status === 'ready' ? sports.result.data : null
  const ready = cityOptions !== null && sportOptions !== null
  return <section className="surface workspace-panel form-panel" aria-labelledby="facility-form-title">
    <h2 id="facility-form-title">{venue ? tf("Edit {0}", venue.name) : t("New facility")}</h2>
    <p className="muted">{t("New venues and changes to approved listings go through verification.")}</p>
    <RequestError error={failure} />
    {lookupError && <Feedback title={t("City or sport options unavailable")} error>
      <button className="button button-outline" onClick={() => { cities.retry(); sports.retry() }}>{t("Retry options")}</button>
    </Feedback>}
    {!ready && !lookupError && <p role="status">{t("Loading city and sport options…")}</p>}
    {ready && <form onSubmit={submit}>
      <fieldset disabled={busy} className="editor-grid" aria-label={t("Facility details")}>
        <Field label={t("Venue name")}>{id => <input id={id} name="name" required maxLength={120} defaultValue={venue?.name} />}</Field>
        <Field label={t("City")}>{id => <select id={id} name="city" required defaultValue={venue?.city_id ?? cityOptions[0]?.id}>
          {cityOptions.map(city => <option value={city.id} key={city.id}>{t(city.name)}</option>)}
        </select>}</Field>
        <Field label={t("Address")}>{id => <input id={id} name="address" required maxLength={200} defaultValue={venue?.address} />}</Field>
        <Field label={t("Hourly price (₸)")}>{id => <input id={id} name="price" required type="number" min="1" max="2147483647" defaultValue={venue?.hourly_price_kzt} />}</Field>
        <Field label={t("Opening time")}>{id => <input id={id} name="opens" type="time" required defaultValue={venue?.opens_at ?? '09:00'} />}</Field>
        <Field label={t("Closing time")}>{id => <input id={id} name="closes" type="time" required defaultValue={venue?.closes_at ?? '22:00'} />}</Field>
        <div className="span-all">
          <fieldset className="sports-options"><legend>{t("Sports")}</legend>
            {sportOptions.map((sport, index) => <label key={sport.id}><input type="checkbox" name="sport" value={sport.id} defaultChecked={venue ? venue.sport_ids.includes(sport.id) : index === 0} /> {sport.name}</label>)}
          </fieldset>
        </div>
        <div className="span-all"><Field label={t("Description")}>{id => <textarea id={id} name="description" rows={3} maxLength={5000} defaultValue={venue?.description} />}</Field></div>
        <div className="span-all"><Field label={t("Amenities")} help={t("Separate amenities with commas.")}>{id => <input id={id} name="amenities" maxLength={600} defaultValue={venue?.amenities.join(', ')} />}</Field></div>
        <Field label={t("Latitude (optional)")}>{id => <input id={id} name="lat" type="number" step="0.000001" min="-90" max="90" defaultValue={venue?.latitude ?? ''} />}</Field>
        <Field label={t("Longitude (optional)")}>{id => <input id={id} name="lng" type="number" step="0.000001" min="-180" max="180" defaultValue={venue?.longitude ?? ''} />}</Field>
        <label className="span-all check-control"><input name="active" type="checkbox" defaultChecked={venue?.is_active ?? true} /> {t("Active facility")}</label>
        <div className="span-all action-row">
          <button className="button button-primary" type="submit">{busy ? t("Saving…") : t("Save facility")}</button>
          <button className="button button-outline" type="button" onClick={cancel}>{t("Cancel")}</button>
        </div>
      </fieldset>
    </form>}
  </section>
}

function VenueTable({ venues, edit }: { venues: OwnedFacility[]; edit: (venue: OwnedFacility) => void }) {
  if (!venues.length) return <p className="schedule-notice muted">{t("You haven’t added any facilities yet.")}</p>
  return <div className="table-region" role="region" aria-label={t("Your facilities table")} tabIndex={0}>
    <table>
      <thead><tr><th scope="col">{t("Venue")}</th><th scope="col">{t("Hourly rate")}</th><th scope="col">{t("Verification")}</th><th scope="col">{t("Actions")}</th></tr></thead>
      <tbody>{venues.map(venue => <tr key={venue.id}>
        <th scope="row"><strong>{venue.name}</strong><small>{t(venue.city.name)} · {venue.is_sample ? t("Sample venue") : venue.address}</small></th>
        <td>{money(venue.hourly_price_kzt)}</td>
        <td><ReviewStatus status={venue.verification_status} />{!venue.is_active && <small>{t("Inactive")}</small>}{venue.review_reason && <small>{venue.review_reason}</small>}</td>
        <td><div className="action-row nowrap">
          <button className="button button-outline" type="button" aria-label={tf("Edit {0}", venue.name)} onClick={() => edit(venue)}>{t("Edit")}</button>
          <Link className="text-link table-link" to={`/owner/calendar?facility=${venue.id}`} aria-label={tf("Schedule for {0}", venue.name)}>{t("Schedule")}</Link>
        </div></td>
      </tr>)}</tbody>
    </table>
  </div>
}

function SlotEditor({ venue, date, entry, done, close }: {
  venue: OwnedFacility; date: string; entry: OwnerSlot | 'slot' | 'block'; done: (message: string) => void; close: () => void;
}) {
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<ApiError | null>(null)
  const request = useRef<{ payload: string; key: string } | null>(null)
  const isBlock = entry === 'block'
  const existing = typeof entry === 'object' ? entry : null
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setFailure(null)
    const form = new FormData(event.currentTarget)
    const start = String(form.get('start'))
    const end = String(form.get('end'))
    try {
      const interval = { starts_at: utcFromLocal(date, start), ends_at: utcFromLocal(date, end) }
      const price = form.get('override')
      const body = isBlock ? { ...interval, reason: String(form.get('reason')) }
        : { ...interval, price_override_kzt: price ? Number(price) : null, ...(existing ? { is_published: form.has('published') } : {}) }
      let idempotencyKey: string | undefined
      if (isBlock) {
        const payload = JSON.stringify(body)
        if (request.current?.payload !== payload) request.current = { payload, key: crypto.randomUUID() }
        idempotencyKey = request.current.key
      }
      const path = existing ? `/owner/slots/${existing.id}/` : `${ownerPath}${venue.id}/${isBlock ? 'blocks' : 'slots'}/`
      await api(path, { body, method: existing ? 'PATCH' : 'POST', idempotencyKey })
      done(isBlock ? 'Time blocked.' : existing ? 'Slot updated.' : 'Slot published.')
    } catch (error) {
      setFailure(messageError(error))
    } finally {
      setBusy(false)
    }
  }
  return <div className="inline-editor">
    <h3>{isBlock ? t("Block time") : existing ? t("Edit slot") : t("Publish a slot")}</h3>
    <RequestError error={failure} />
    <form onSubmit={submit}>
      <fieldset disabled={busy} className="editor-grid" aria-label={isBlock ? t("Manual block") : t("Slot details")}>
        <Field label={t("Start time")}>{id => <input id={id} name="start" type="time" required defaultValue={existing ? localTime(existing.starts_at) : venue.opens_at} />}</Field>
        <Field label={t("End time")}>{id => <input id={id} name="end" type="time" required defaultValue={existing ? localTime(existing.ends_at) : undefined} />}</Field>
        <div className="span-all">{isBlock
          ? <Field label={t("Block reason (optional)")}>{id => <input id={id} name="reason" maxLength={240} />}</Field>
          : <Field label={t("Hourly price override (optional)")}>{id => <input id={id} name="override" type="number" min="1" max="2147483647" defaultValue={existing?.price_override_kzt ?? ''} />}</Field>}</div>
        {existing && <label className="span-all check-control"><input type="checkbox" name="published" defaultChecked={existing.is_published} /> {t("Published")}</label>}
        <div className="span-all action-row">
          <button className="button button-primary" type="submit">{busy ? t("Saving…") : isBlock ? t("Save block") : t("Save slot")}</button>
          <button className="button button-outline" type="button" onClick={close}>{t("Cancel")}</button>
        </div>
      </fieldset>
    </form>
  </div>
}

function VenueSchedule({ venues, approved }: { venues: OwnedFacility[]; approved: boolean }) {
  const [query, setQuery] = useSearchParams()
  const venue = venues.find(item => item.id === query.get('facility')) ?? venues[0]
  const date = calendarDay(query.get('date') ?? almatyToday())
  const { result, retry } = useResource<OwnerCalendar>(venue ? `${ownerPath}${venue.id}/schedule/?date=${encodeURIComponent(date)}` : null)
  const [editor, setEditor] = useState<{ scope: string; entry: OwnerSlot | 'slot' | 'block' } | null>(null)
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<ApiError | null>(null)
  if (!venue) return <Feedback title={t("Add a facility to schedule it")}><Link to="/owner/facilities" className="button button-primary">{t("Go to facilities")}</Link></Feedback>
  const scope = venue.id + date
  const activeEditor = editor?.scope === scope ? editor.entry : null
  const canManage = approved && venue.is_active && venue.verification_status === 'APPROVED'

  function done(message: string) {
    setEditor(null)
    setNotice(message)
    retry()
  }

  async function release(id: string) {
    if (busy) return
    setBusy(true)
    setFailure(null)
    try {
      await api(`/owner/blocks/${id}/`, { method: 'DELETE' })
      done('Block released.')
    } catch (error) {
      setFailure(messageError(error))
    } finally {
      setBusy(false)
    }
  }

  function select(venueId: string, day: string) {
    setEditor(null)
    setFailure(null)
    setNotice('')
    setQuery({ facility: venueId, date: day })
  }

  return <section className="surface workspace-panel schedule-panel">
    <div className="section-heading"><div><h2>{t("Facility schedule")}</h2><p className="muted">{t("Almaty time · Hours")} {venue.opens_at}–{venue.closes_at}</p></div><ReviewStatus status={venue.verification_status} /></div>
    <div className="schedule-controls">
      <Field label={t("Facility")}>{id => <select id={id} value={venue.id} onChange={event => select(event.currentTarget.value, date)}>
        {venues.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
      </select>}</Field>
      <DateControl date={date} onChange={day => select(venue.id, day)} />
    </div>
    {canManage ? <div className="action-row">
      <button className="button button-primary" type="button" onClick={() => setEditor({ scope, entry: 'slot' })}>{t("Add slot")}</button>
      <button className="button button-outline" type="button" onClick={() => setEditor({ scope, entry: 'block' })}>{t("Block time")}</button>
    </div> : <p className="message">{t("An approved owner and an active, approved facility are required to publish slots or add blocks.")}</p>}
    {canManage && activeEditor && <SlotEditor key={scope + (typeof activeEditor === 'object' ? activeEditor.id : activeEditor)} venue={venue} date={date} entry={activeEditor} done={done} close={() => setEditor(null)} />}
    {notice && <p className="message" role="status">{t(notice)}</p>}
    <RequestError error={failure} />
    {result.status === 'loading' && <p className="schedule-notice muted" role="status">{t("Loading schedule…")}</p>}
    {result.status === 'error' && <Feedback title={t("Could not load schedule")} error><p>{result.error.message}</p><button className="button button-outline" onClick={retry}>{t("Try again")}</button></Feedback>}
    {result.status === 'ready' && <>
      {result.data.slots.length > 0 ? <div className="table-region schedule-table" role="region" aria-label={t("Schedule table")} tabIndex={0}>
        <table>
          <thead><tr><th scope="col">{t("Time")}</th><th scope="col">{t("Status")}</th><th scope="col">{t("Slot price")}</th>{canManage && <th scope="col">{t("Action")}</th>}</tr></thead>
          <tbody>{result.data.slots.map(slot => <tr key={slot.id}>
            <th scope="row"><SlotTime slot={slot} /></th><td><SlotStatus state={slot.availability} /></td><td>{money(slot.total_price_kzt)}</td>
            {canManage && <td>{['AVAILABLE', 'UNAVAILABLE'].includes(slot.availability)
              ? <button className="button button-outline" type="button" aria-label={tf("Edit slot {0}", localTime(slot.starts_at))} onClick={() => setEditor({ scope, entry: slot })}>{t("Edit")}</button>
              : <span className="muted">—</span>}</td>}
          </tr>)}</tbody>
        </table>
      </div> : <p className="schedule-notice muted">{t("No slots on this date.")}</p>}
      {result.data.blocks.length > 0 && <section className="block-list" aria-label={t("Manual blocks")}>
        <h3>{t("Manual blocks")}</h3>
        {result.data.blocks.map(block => <div key={block.id}>
          <span><strong><SlotTime slot={block} /></strong>{block.reason && <small>{block.reason}</small>}</span>
          {approved && <button className="button button-outline" type="button" onClick={() => release(block.id)} disabled={busy}>{t("Release block")}</button>}
        </div>)}
      </section>}
    </>}
  </section>
}

function OwnerContent() {
  const { session, retry: refreshSession } = useSession()
  const { pathname } = useLocation()
  const { result, retry } = useResource<OwnedFacility[]>(ownerPath)
  const [editing, setEditing] = useState<OwnedFacility | 'new' | null>(null)
  const [notice, setNotice] = useState('')
  const approved = session.status === 'authenticated' && session.user.owner_status === 'APPROVED'
  const isCalendar = pathname === '/owner/calendar'
  const isFacilities = pathname === '/owner/facilities'
  const title = isCalendar ? 'Calendar' : isFacilities ? 'Facilities' : 'Overview'
  const overview = approved && !isCalendar && !isFacilities
  const reservations = useResource<BookingPage>(overview ? '/owner/bookings/?period=upcoming&page_size=1' : null)
  const openMatches = useResource<ResultPage<Match>>(overview ? '/owner/matches/?status=OPEN&page_size=1' : null)

  return <>
    <div className="page-intro business-intro"><span className="eyebrow">{t("OYNA / BUSINESS")}</span><h1>{t(title)}</h1>
      <p className="muted">{isCalendar ? t("Publish times, adjust available slots and manage offline blocks.") : t("Manage your venues, verification and schedules.")}</p></div>
    {session.status === 'authenticated' && session.user.owner_status && !approved && <div className="message verification-banner">
      <div><ReviewStatus status={session.user.owner_status} /> <span>{t("Owner verification is required for scheduling. You can still prepare facility drafts.")}</span></div>
      <button className="button button-outline" type="button" onClick={refreshSession}>{t("Refresh status")}</button>
    </div>}
    {notice && <p className="message" role="status">{t(notice)}</p>}
    {result.status === 'loading' && <Feedback title={t("Loading your facilities…")} />}
    {result.status === 'error' && <Feedback title={t("Could not load your facilities")} error>
      <p>{result.error.message}</p><button className="button button-outline" onClick={retry}>{t("Try again")}</button>
    </Feedback>}
    {result.status === 'ready' && (isCalendar ? <VenueSchedule venues={result.data} approved={approved} /> : <>
      {!isFacilities && <div className={`metric-grid ${approved ? 'metric-grid-reservations' : ''}`}>
        {([
          ['Total facilities', result.data.length],
          ['Live venues', approved ? result.data.filter(item => item.is_active && item.verification_status === 'APPROVED').length : 0],
          ['Pending review', result.data.filter(item => item.verification_status === 'PENDING').length],
        ] as const).map(([label, value]) => <div className="surface metric" key={label}><span>{t(label)}</span><strong>{value}</strong></div>)}
        {approved && <Link className="surface metric metric-link" to="/owner/bookings">
          <span>{t("Upcoming reservations")}</span>
          <strong>{reservations.result.status === 'ready' ? reservations.result.data.count : '—'}</strong>
          {reservations.result.status === 'error' && <small>{t("Count unavailable")}</small>}
        </Link>}
        {approved && <Link className="surface metric metric-link" to="/owner/matches">
          <span>{t("Open matches")}</span>
          <strong>{openMatches.result.status === 'ready' ? openMatches.result.data.count : '—'}</strong>
          {openMatches.result.status === 'error' && <small>{t("Count unavailable")}</small>}
        </Link>}
      </div>}
      <section className="surface workspace-panel">
        <div className="section-heading"><h2>{t("Your facilities")}</h2><button className="button button-primary" onClick={() => { setNotice(''); setEditing('new') }}>{t("New facility")}</button></div>
        {editing && <FacilityForm key={editing === 'new' ? 'new' : editing.id} venue={editing === 'new' ? null : editing} cancel={() => setEditing(null)} done={message => {
          setNotice(message); setEditing(null); retry()
        }} />}
        <VenueTable venues={result.data} edit={setEditing} />
      </section>
    </>)}
  </>
}

export function OwnerPage() {
  const { pathname } = useLocation()
  return <BusinessLayout role="OWNER"><OwnerContent key={pathname} /></BusinessLayout>
}
