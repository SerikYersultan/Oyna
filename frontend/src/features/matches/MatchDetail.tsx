import { t } from '../../shared/i18n'
import { useRef, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { money } from '../../shared/almaty'
import { api, ApiError } from '../../shared/api'
import { Feedback } from '../../shared/Feedback'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { BookingSkeleton, BookingTime } from '../bookings/BookingUI'
import { Countdown, MatchBadge, MatchCutoff, MatchPlaces, participationLabels, paymentLabels, SandboxNotice, useMatchClock } from './MatchUI'
import type { HistoryParticipation, Match, Participation, ResultPage } from './types'

function Detail({ id }: { id: string }) {
  const { session } = useSession()
  const player = session.status === 'authenticated' && session.user.role === 'PLAYER'
  const location = useLocation()
  const match = useResource<Match>(`/matches/${id}/`, 7000)
  const mine = useResource<ResultPage<HistoryParticipation>>(player ? `/me/participations/?match_id=${id}` : null, 7000)
  const now = useMatchClock(match.result.status === 'ready' ? match.result.data.server_now : undefined)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [dialogOpen, setDialogOpen] = useState(false)
  const busy = useRef(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const retryKeys = useRef<Partial<Record<'join' | 'leave', string>>>({})

  async function act(operation: 'join' | 'leave') {
    if (busy.current) return
    busy.current = true
    setPending(true)
    setError('')
    setNotice('')
    const key = retryKeys.current[operation] ??= crypto.randomUUID()
    try {
      await api<Participation>(`/matches/${id}/${operation}/`, { body: {}, idempotencyKey: key })
      delete retryKeys.current[operation]
      setNotice(operation === 'join' ? 'Your place is held. Continue to mock payment.' : 'You left the match. Your place was released.')
      dialog.current?.close()
      match.retry()
      mine.retry()
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Could not complete the request.')
      if (error instanceof ApiError && error.status === 409) {
        dialog.current?.close()
        match.retry()
        mine.retry()
      }
    } finally {
      busy.current = false
      setPending(false)
    }
  }

  if (match.result.status === 'loading') return <BookingSkeleton label={t("Loading match…")} />
  if (match.result.status === 'error') return <Feedback title={match.result.error.status === 404 ? t("Match unavailable") : t("Could not load this match")} error>
    <p>{match.result.error.message}</p><button className="button button-outline" onClick={match.retry}>{t("Try again")}</button>
    <Link className="button button-outline" to="/matches">{t("Browse open matches")}</Link>
  </Feedback>
  const data = match.result.data
  const entry = mine.result.status === 'ready' ? mine.result.data.results[0] : undefined
  const active = entry && entry.participation_status !== 'RELEASED'
  const beforeCutoff = data.accepting_joins && now < Date.parse(data.cutoff_at)
  return <section className="booking-shell match-page">
    <Link className="text-link back-link" to="/matches">{t("All open matches")}</Link>
    <div className="booking-heading">
      <div className="action-row"><MatchBadge status={data.status} /><span className="pill">{t("Football · 5 vs 5")}</span>{data.is_sample && <span className="pill pill-pending">{t("Sample venue")}</span>}</div>
      <h1>{data.title}</h1><p className="muted"><BookingTime slot={data} year /> · {data.facility_name}, {t(data.city)}</p>
    </div>
    <SandboxNotice />
    {notice && <p className="message" role="status">{t(notice)}</p>}
    {error && !dialogOpen && <p className="message message-error" role="alert">{error}</p>}
    <div className="checkout-grid match-detail-grid">
      <section className="surface detail-panel match-pitch-panel">
        <div className="section-heading"><h2>{t("Player places")}</h2><span className="pill">{t("10-player match")}</span></div>
        <MatchPlaces match={data} pitch />
        <ul className="match-legend"><li><span className="legend-paid">✓</span> {t("Paid")}</li><li><span className="legend-held">…</span> {t("Held")}</li><li><span className="legend-free">+</span> {t("Unallocated")}</li></ul>
        <div className="match-card-line"><strong>{data.paid_count}{t("/10 paid")}</strong><span className="muted">{data.held_count}{t("/10 held ·")} {data.remaining_places} {t("places left")}</span></div>
        <progress className="match-progress" aria-label={t("Paid players")} max={10} value={data.paid_count} />
        <Link className="text-link table-link" to={`/facilities/${data.facility_id}`}>{data.facility_name}</Link>
      </section>
      <section className="surface checkout-summary" aria-label={t("Your place")}>
        <h2>{t("Your place")}</h2>
        <div className="checkout-line"><span>{t("Per player")}</span><strong>{money(data.price_per_player_kzt)}</strong></div>
        <div className="match-cutoff">
          <span className="eyebrow">{t("REGISTRATION CUTOFF")}</span>
          {data.status === 'OPEN' && <Countdown cutoff={data.cutoff_at} now={now} />}
          <small className="muted"><MatchCutoff instant={data.cutoff_at} /></small>
        </div>
        {data.status === 'OPEN' && <p className="muted">{t("All ten places must be paid before cutoff to confirm the match.")}</p>}
        {data.status === 'EXPIRED' && <p className="muted">{t("The match expired before all ten players paid. Successful mock payments were refunded.")}</p>}
        {entry && <div className="message"><strong>{t(participationLabels[entry.participation_status])}</strong><p>{t("Mock payment ·")} {t(paymentLabels[entry.payment_status])}</p></div>}
        {active && entry.payment_status === 'PENDING' && beforeCutoff && <Link className="button button-primary" to={`/payments/${entry.payment_id}`}>{t("Continue to mock payment")}</Link>}
        {entry?.booking_id && <Link className="button button-primary" to={`/bookings/${entry.booking_id}`}>{t("View group booking")}</Link>}
        {entry?.can_leave && beforeCutoff && <button className="button button-outline" onClick={() => { setError(''); setDialogOpen(true); dialog.current?.showModal() }}>{t("Leave match")}</button>}
        {player && mine.result.status === 'error' && <button className="button button-outline" onClick={mine.retry}>{t("Retry participation status")}</button>}
        {player && mine.result.status === 'ready' && !active && beforeCutoff && data.remaining_places > 0 &&
          <button className="button button-primary" onClick={() => act('join')} disabled={pending}>{pending ? t("Holding place…") : t("Join open match")}</button>}
        {!active && beforeCutoff && data.remaining_places === 0 && <p className="message">{t("All places are held.")}</p>}
        {session.status === 'anonymous' && beforeCutoff && data.remaining_places > 0 &&
          <Link className="button button-primary" to="/login" state={{ returnTo: location.pathname }}>{t("Sign in to join")}</Link>}
        {session.status === 'authenticated' && !player && beforeCutoff && <p className="muted">{t("Use a Player account to join.")}</p>}
      </section>
    </div>
    <dialog ref={dialog} className="booking-dialog" aria-labelledby="leave-title" onClose={() => setDialogOpen(false)} onCancel={event => { if (pending) event.preventDefault() }}>
      <h2 id="leave-title">{t("Leave this match?")}</h2>
      <p className="muted">{t("Your place will be released. If you paid, your mock payment will be refunded.")}</p>
      {error && <p className="message message-error" role="alert">{error}</p>}
      <div className="action-row dialog-actions">
        <button className="button button-outline" autoFocus disabled={pending} onClick={() => dialog.current?.close()}>{t("Keep my place")}</button>
        <button className="button button-danger" disabled={pending} onClick={() => act('leave')}>{pending ? t("Leaving…") : t("Confirm leave")}</button>
      </div>
    </dialog>
  </section>
}

export function MatchDetailPage() {
  const { id } = useParams()
  return id && <Detail key={id} id={encodeURIComponent(id)} />
}
