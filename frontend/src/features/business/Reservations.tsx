import { t } from '../../shared/i18n'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { money } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { Field } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { BookingSkeleton, BookingStatus, BookingTime, periodLabels } from '../bookings/BookingUI'
import { BookingPagination } from '../bookings/History'
import type { BookingPage, OwnerBooking, Period } from '../bookings/types'
import type { OwnedFacility } from '../facilities/types'
import { BusinessLayout } from './Business'

function OwnerReservationList() {
  const venues = useResource<OwnedFacility[]>('/owner/facilities/')
  const [params, setParams] = useSearchParams()
  const query = new URLSearchParams(params)
  if (!query.has('period')) query.set('period', 'upcoming')
  const { result, retry } = useResource<BookingPage<OwnerBooking>>(`/owner/bookings/?${query}`)

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new URLSearchParams()
    for (const [key, value] of new FormData(event.currentTarget)) if (value) data.set(key, String(value))
    setParams(data)
  }

  return <>
    <div className="page-intro business-intro"><span className="eyebrow">{t("OYNA / BUSINESS")}</span><h1>{t("Reservations")}</h1>
      <p className="muted">{t("Private and group reservations at your facilities.")}</p>
    </div>
    <section className="surface workspace-panel">
      <form className="owner-booking-filter" onSubmit={filter} aria-label={t("Filter reservations")} key={params.toString()}>
        <Field label={t("Facility")}>{id => <select id={id} name="facility_id" defaultValue={params.get('facility_id') ?? ''} key={venues.result.status}>
          <option value="">{t("All facilities")}</option>
          {venues.result.status === 'ready' && venues.result.data.map(venue => <option value={venue.id} key={venue.id}>{venue.name}</option>)}
        </select>}</Field>
        <Field label={t("Reservation date")}>{id => <input id={id} name="date" type="date" defaultValue={params.get('date') ?? ''} />}</Field>
        <Field label={t("Reservation history")}>{id => <select id={id} name="period" defaultValue={query.get('period') ?? 'upcoming'}>
          {(Object.keys(periodLabels) as Period[]).map(period => <option key={period} value={period}>{t(periodLabels[period])}</option>)}
        </select>}</Field>
        <button type="submit" className="button button-forest">{t("Apply filters")}</button>
      </form>
      {result.status === 'loading' && <BookingSkeleton label={t("Loading facility reservations…")} compact />}
      {result.status === 'error' && <Feedback title={t("Could not load facility reservations")} error>
        <p>{result.error.message}</p><button type="button" className="button button-outline" onClick={retry}>{t("Try again")}</button>
        <button type="button" className="button button-outline" onClick={() => setParams({})}>{t("Reset filters")}</button>
      </Feedback>}
      {result.status === 'ready' && (result.data.results.length ? <>
        <div className="table-region" role="region" aria-label={t("Facility reservations table")} tabIndex={0}>
          <table><thead><tr><th scope="col">{t("Facility")}</th><th scope="col">{t("Player")}</th><th scope="col">{t("Almaty time")}</th><th scope="col">{t("Total")}</th><th scope="col">{t("Status")}</th></tr></thead>
            <tbody>{result.data.results.map(booking => <tr key={booking.id}>
              <th scope="row">{booking.facility.name}</th><td>{booking.player_display_name ?? t("Group · 10 players")}</td>
              <td><BookingTime slot={booking} /></td><td>{money(booking.total_price_kzt)}</td>
              <td><BookingStatus booking={booking} /></td>
            </tr>)}</tbody>
          </table>
        </div>
        <BookingPagination params={params} result={result.data} />
      </> : <p className="schedule-notice muted">{t("No reservations match these filters.")}</p>)}
    </section>
  </>
}

function ApprovedReservations() {
  const { session } = useSession()
  return session.status === 'authenticated' && session.user.owner_status === 'APPROVED'
    ? <OwnerReservationList />
    : <Feedback title={t("Owner verification required")}><p>{t("Approved owners can view reservations for their facilities.")}</p></Feedback>
}

export function OwnerReservationsPage() {
  return <BusinessLayout role="OWNER"><ApprovedReservations /></BusinessLayout>
}
