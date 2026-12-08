import { t } from '../../shared/i18n'
import { useRef, useState } from 'react'
import { Link, Navigate, useParams, useSearchParams } from 'react-router-dom'
import { almatyDate, displayDay, localTime, money } from '../../shared/almaty'
import { api, ApiError } from '../../shared/api'
import { Feedback } from '../../shared/Feedback'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { BookingSkeleton } from '../bookings/BookingUI'
import { MatchBadge, MatchPagination, participationLabels, paymentLabels, SandboxNotice } from './MatchUI'
import type { HistoryParticipation, Payment, ResultPage } from './types'

function PaymentCheckout({ initial }: { initial: Payment }) {
  const [payment, setPayment] = useState(initial)
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const submission = useRef<{ outcome: 'SUCCESS' | 'FAILED'; eventKey: string; key: string } | null>(null)
  const lock = useRef(false)

  async function simulate(outcome: 'SUCCESS' | 'FAILED') {
    if (lock.current) return
    lock.current = true
    setBusy(true)
    setFailure('')
    if (submission.current?.outcome !== outcome) {
      submission.current = { outcome, eventKey: crypto.randomUUID(), key: crypto.randomUUID() }
    }
    try {
      setPayment(await api<Payment>(`/payments/${payment.payment_id}/simulate/`, {
        body: { outcome, event_key: submission.current.eventKey }, idempotencyKey: submission.current.key,
      }))
    } catch (error) {
      setFailure(error instanceof ApiError ? error.message : 'The simulation could not be completed.')
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  return <section className="booking-shell match-page payment-page">
    <Link className="text-link back-link" to={`/matches/${payment.match_id}`}>{t("Back to match")}</Link>
    <div className="booking-heading"><span className="eyebrow">{t("OYNA / MATCH PARTICIPATION")}</span><h1>{t("Mock payment checkout")}</h1></div>
    <SandboxNotice />
    <div className="surface checkout-summary payment-panel">
      <div className="match-card-line"><h2>{t("Match contribution")}</h2><span className="pill" role="status">{t(paymentLabels[payment.payment_status])}</span></div>
      <p className="muted">{t("One place in a 5 vs 5 football match.")}</p>
      <div className="checkout-total"><span>{t("Mock total")}</span><strong>{money(payment.amount_kzt)}</strong></div>
      {payment.payment_status === 'REFUNDED' && <p className="message">{t("The mock payment was refunded and your place is released.")}</p>}
      {payment.payment_status === 'FAILED' && <p className="message message-error">{t("The payment failed and your place is released.")}</p>}
      {payment.payment_status === 'SUCCESS' && <p className="message">{payment.booking_id
        ? t("Payment recorded. The match is confirmed.") : t("Payment recorded. The match confirms when all ten players have paid by cutoff.")}</p>}
      {failure && <p className="message message-error" role="alert">{failure}</p>}
      {payment.payment_status === 'PENDING' && payment.simulation_enabled && <div className="payment-actions">
        <button className="button button-primary" onClick={() => simulate('SUCCESS')} disabled={busy}>{busy ? t("Processing…") : t("Simulate success")}</button>
        <button className="button button-outline" onClick={() => simulate('FAILED')} disabled={busy}>{t("Simulate failure")}</button>
      </div>}
      {!payment.simulation_enabled && <p className="muted">{t("Mock simulation is disabled in this environment.")}</p>}
      {payment.booking_id && <Link className="button button-primary" to={`/bookings/${payment.booking_id}`}>{t("View group booking")}</Link>}
      <Link className="button button-outline" to={`/matches/${payment.match_id}`}>{t("Return to match")}</Link>
    </div>
  </section>
}

function PaymentContent({ id }: { id: string }) {
  const { result, retry } = useResource<Payment>(`/payments/${encodeURIComponent(id)}/`)
  if (result.status === 'loading') return <BookingSkeleton label={t("Loading mock payment…")} />
  if (result.status === 'error') return <Feedback title={t("Payment unavailable")} error>
    <p>{result.error.message}</p>{result.error.status !== 404 && <button className="button button-outline" onClick={retry}>{t("Try again")}</button>}
    <Link className="button button-outline" to="/participations">{t("My matches")}</Link>
  </Feedback>
  return <PaymentCheckout initial={result.data} key={id} />
}

function PlayerGate({ children }: { children: React.ReactNode }) {
  const { session, retry } = useSession()
  if (session.status === 'loading') return <BookingSkeleton label={t("Checking your session…")} />
  if (session.status === 'error') return <Feedback title={t("Session unavailable")} error><button className="button button-outline" onClick={retry}>{t("Try again")}</button></Feedback>
  if (session.status !== 'authenticated') return <Navigate to="/login" replace />
  if (session.user.role !== 'PLAYER') return <Feedback title={t("Player account required")} error><Link className="button button-outline" to="/profile">{t("My account")}</Link></Feedback>
  return children
}

export function PaymentPage() {
  const { id } = useParams()
  return <PlayerGate>{id && <PaymentContent id={id} />}</PlayerGate>
}

function ParticipationContent() {
  const [params] = useSearchParams()
  const { result, retry } = useResource<ResultPage<HistoryParticipation>>(`/me/participations/?${params}`)
  return <section className="booking-shell match-page">
    <div className="booking-heading"><span className="eyebrow">{t("OYNA / PLAYER")}</span><h1>{t("My matches")}</h1><p className="muted">{t("Track your places, mock payments and group bookings.")}</p></div>
    <SandboxNotice />
    <nav className="booking-tabs" aria-label={t("Participation filters")}>
      <Link to="/participations" aria-current={!params.has('status') ? 'page' : undefined}>{t("All")}</Link>
      {Object.entries(participationLabels).map(([key, label]) => <Link key={key} to={`?status=${key}`} aria-current={params.get('status') === key ? 'page' : undefined}>{label}</Link>)}
    </nav>
    {result.status === 'loading' && <BookingSkeleton label={t("Loading match history…")} compact />}
    {result.status === 'error' && <Feedback title={t("Could not load match history")} error><p>{result.error.message}</p><button className="button button-outline" onClick={retry}>{t("Try again")}</button></Feedback>}
    {result.status === 'ready' && (result.data.results.length ? <>
      <div className="booking-list">{result.data.results.map(entry => <article className="surface participation-card" key={entry.participation_id}>
        <div><div className="action-row"><MatchBadge status={entry.match_status} /><span className="pill">{t(participationLabels[entry.participation_status])}</span></div>
          <h2>{entry.match_title}</h2><p className="muted">{entry.facility_name} · {displayDay(almatyDate(new Date(entry.starts_at)))} · {localTime(entry.starts_at)} {t("Almaty time")}</p>
        </div>
        <div><strong>{money(entry.amount_kzt)}</strong><p className="muted">{t("Mock payment ·")} {t(paymentLabels[entry.payment_status])}</p></div>
        <div className="action-row">{entry.booking_id && <Link className="button button-primary" to={`/bookings/${entry.booking_id}`}>{t("Group booking")}</Link>}
          <Link className="button button-outline" to={`/matches/${entry.match_id}`}>{t("Match details")}</Link></div>
      </article>)}</div>
      <MatchPagination page={result.data} params={params} />
    </> : <Feedback title={t("No match participation to show")}><Link className="button button-primary" to="/matches">{t("Browse open matches")}</Link></Feedback>)}
  </section>
}

export function ParticipationPage() {
  return <PlayerGate><ParticipationContent /></PlayerGate>
}
