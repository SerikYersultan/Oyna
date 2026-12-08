import { t } from '../../shared/i18n'
import { useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { calendarDay, money } from '../../shared/almaty'
import { api, ApiError } from '../../shared/api'
import { Feedback, LocationPin } from '../../shared/Feedback'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import type { Calendar, Detail, Slot } from '../facilities/types'
import { BookingPhoto, BookingSkeleton, BookingTime } from './BookingUI'
import type { Booking } from './types'

function Review({ venue, slot, back, refresh, loading }: { venue: Detail; slot: Slot | undefined; back: string; refresh: () => void; loading: boolean }) {
  const { session } = useSession()
  const location = useLocation()
  const navigate = useNavigate()
  const pendingRef = useRef(false)
  const key = useRef<{ price: number; key: string } | null>(null)
  const [pending, setPending] = useState(false)
  const [failure, setFailure] = useState<ApiError | null>(null)
  const [updatedPrice, setUpdatedPrice] = useState<number | null>(null)
  const total = updatedPrice ?? slot?.total_price_kzt ?? 0
  const returnTo = location.pathname + location.search

  async function reserve() {
    if (!slot?.bookable || pendingRef.current) return
    pendingRef.current = true
    setPending(true)
    setFailure(null)
    if (key.current?.price !== total) key.current = { price: total, key: crypto.randomUUID() }
    try {
      const booking = await api<Booking>('/bookings/', {
        body: { slot_id: slot.id, expected_total_price_kzt: total }, idempotencyKey: key.current.key,
      })
      navigate(`/bookings/${booking.id}`, { replace: true, state: { confirmed: true } })
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setFailure(error)
      if (error.code === 'PRICE_CHANGED') {
        const amount = Number(error.fields.total_price_kzt?.[0])
        if (Number.isSafeInteger(amount) && amount >= 0) setUpdatedPrice(amount)
      } else if (error.status === 409 || error.status === 404 || error.status === 400) {
        setUpdatedPrice(null)
        refresh()
      }
    } finally {
      pendingRef.current = false
      setPending(false)
    }
  }

  if (loading) return <BookingSkeleton label={t("Refreshing availability…")} />
  if (!slot?.bookable) return <Feedback title={t("This time is unavailable")} error>
    <p>{failure?.message ?? t("Choose another time from the current facility calendar.")}</p>
    <Link className="button button-primary" to={back}>{t("See updated availability")}</Link>
    {session.status === 'authenticated' && session.user.role === 'PLAYER' && <Link className="button button-outline" to="/bookings">{t("My bookings")}</Link>}
  </Feedback>

  return <div className="checkout-grid">
    <section className="surface checkout-venue" aria-label={t("Selected facility")}>
      <BookingPhoto url={venue.cover_photo_url} className="checkout-image" />
      <div className="checkout-venue-body">
        <div className="flex flex-wrap gap-2">
          <span className="pill">{t("Private reservation")}</span>
          {venue.is_sample && <span className="pill pill-pending">{t("Sample venue")}</span>}
        </div>
        <h2>{venue.name}</h2>
        <p className="venue-address"><LocationPin /> <span>{t(venue.city.name)} · {venue.address}</span></p>
        <dl className="booking-facts">
          <div><dt>{t("Date and time")}</dt><dd><BookingTime slot={slot} year /></dd></div>
          <div><dt>{t("Duration")}</dt><dd>{slot.duration_minutes} {t("minutes")}</dd></div>
          <div><dt>{t("Timezone")}</dt><dd>{t("Asia/Almaty")}</dd></div>
        </dl>
      </div>
    </section>
    <section className="surface checkout-summary" aria-labelledby="summary-title">
      <h2 id="summary-title">{t("Booking summary")}</h2>
      <div className="checkout-line"><span>{slot.duration_minutes}{t("-minute venue reservation")}</span><strong>{money(total)}</strong></div>
      <div className="checkout-total"><span>{t("Total")}</span><strong>{money(total)}</strong></div>
      <p className="muted">{t("No online payment is collected. Cancel at least two hours before the start.")}</p>
      {updatedPrice !== null && <p className="muted">{t("Previous quote")} {money(slot.total_price_kzt)}</p>}
      {failure && <p role="alert" className={`message ${failure.code === 'PRICE_CHANGED' ? '' : 'message-error'}`}>{failure.message}</p>}
      {session.status === 'anonymous' && <Link to="/login" state={{ returnTo }} className="button button-primary">{t("Sign in to reserve")}</Link>}
      {session.status === 'authenticated' && session.user.role === 'PLAYER' &&
        <button type="button" className="button button-primary" disabled={pending} onClick={reserve}>
          {pending ? t("Confirming…") : updatedPrice !== null ? t("Confirm updated price") : t("Confirm reservation")}
        </button>}
      {session.status === 'authenticated' && session.user.role !== 'PLAYER' && <p className="message">{t("A Player account is required to reserve a venue.")}</p>}
      {session.status === 'loading' && <p role="status" className="muted">{t("Checking your session…")}</p>}
      {session.status === 'error' && <Link to="/login" state={{ returnTo }} className="button button-outline">{t("Open sign-in")}</Link>}
      <Link className="text-link checkout-back" to={back}>{t("Choose another time")}</Link>
    </section>
  </div>
}

function CheckoutForSlot({ id, date, slotId }: { id: string; date: string; slotId: string }) {
  const venue = useResource<Detail>(`/facilities/${encodeURIComponent(id)}/`)
  const availability = useResource<Calendar>(`/facilities/${encodeURIComponent(id)}/availability/?date=${date}`)
  const back = `/facilities/${encodeURIComponent(id)}?date=${date}`
  const unavailable = venue.result.status === 'error' || availability.result.status === 'error'
  const facility = venue.result.status === 'ready' ? venue.result.data : null
  return <section className="booking-shell">
    <Link className="text-link back-link" to={back}>{t("Back to availability")}</Link>
    <div className="booking-heading">
      <span className="eyebrow">{t("OYNA / PRIVATE RESERVATION")}</span>
      <h1>{t("Review your reservation")}</h1>
    </div>
    {unavailable && <Feedback title={t("Could not load the reservation")} error>
      <button className="button button-outline" onClick={() => { venue.retry(); availability.retry() }}>{t("Try again")}</button>
      <Link className="button button-outline" to={back}>{t("Back to venue")}</Link>
    </Feedback>}
    {!unavailable && !facility && <BookingSkeleton label={t("Loading reservation…")} />}
    {!unavailable && facility &&
      <Review venue={facility} back={back} refresh={availability.retry} loading={availability.result.status === 'loading'}
        slot={availability.result.status === 'ready' ? availability.result.data.slots.find(item => item.id === slotId) : undefined} />}
  </section>
}

export function CheckoutPage() {
  const { id } = useParams()
  const [query] = useSearchParams()
  const date = calendarDay(query.get('date'))
  const slotId = query.get('slot')
  if (!id || !slotId || query.get('date') !== date) return <Feedback title={t("Choose a time to reserve")}>
    <p>{t("Pick an available slot in the facility calendar.")}</p>
    <Link className="button button-primary" to={id ? `/facilities/${encodeURIComponent(id)}?date=${date}` : '/facilities'}>{t("Find an available time")}</Link>
  </Feedback>
  return <CheckoutForSlot key={id + date + slotId} id={id} date={date} slotId={slotId} />
}
