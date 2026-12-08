import { t, tf } from '../../shared/i18n'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { almatyDate, displayDay, localTime, money } from '../../shared/almaty'
import { BookingTime } from '../bookings/BookingUI'
import type { Match, MatchStatus, ParticipationStatus, PaymentStatus, ResultPage } from './types'

export const participationLabels: Record<ParticipationStatus, string> = {
  PENDING_PAYMENT: 'Payment pending', PAID: 'Paid', RELEASED: 'Released',
}
export const paymentLabels: Record<PaymentStatus, string> = {
  PENDING: 'Pending', SUCCESS: 'Successful', FAILED: 'Failed', REFUNDED: 'Refunded',
}

export function SandboxNotice() {
  return <div className="sandbox-notice"><strong>{t("Mock payment")}</strong><span>{t("No real money will be charged")}</span></div>
}

export function MatchBadge({ status }: { status: MatchStatus }) {
  return <span className={`pill match-badge match-${status.toLowerCase()}`}>{status === 'OPEN' ? t("Open") : status === 'CONFIRMED' ? t("Confirmed") : t("Expired")}</span>
}

export function MatchCutoff({ instant }: { instant: string }) {
  return <>{displayDay(almatyDate(new Date(instant)))} · {localTime(instant)} {t("Almaty time")}</>
}

export function useMatchClock(serverNow: string | undefined) {
  const [sample, setSample] = useState(() => Date.now())
  const [anchor, setAnchor] = useState<{ server: number; client: number } | null>(null)
  useEffect(() => {
    const timer = window.setInterval(() => setSample(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  useEffect(() => {
    if (!serverNow) return
    // Set the anchor in the next frame so the clock also updates when a fresh server response arrives.
    const frame = requestAnimationFrame(() => setAnchor({ server: Date.parse(serverNow), client: Date.now() }))
    return () => cancelAnimationFrame(frame)
  }, [serverNow])
  return anchor ? anchor.server + Math.max(0, sample - anchor.client) : sample
}

export function Countdown({ cutoff, now }: { cutoff: string; now: number }) {
  const remaining = Math.max(0, Math.ceil((Date.parse(cutoff) - now) / 1000))
  if (!remaining) return <strong>{t("Registration closed")}</strong>
  const hours = Math.floor(remaining / 3600)
  const minutes = Math.floor((remaining % 3600) / 60)
  const seconds = remaining % 60
  return <strong className="match-countdown" role="timer">{hours}h {minutes.toString().padStart(2, '0')}m {seconds.toString().padStart(2, '0')}s</strong>
}

export function MatchPlaces({ match, pitch = false }: { match: Match; pitch?: boolean }) {
  return <div className={pitch ? 'match-places match-pitch' : 'match-places'} role="img" aria-label={tf("{0} paid, {1} held, capacity {2}", match.paid_count, match.held_count, match.capacity)}>
    {Array.from({ length: match.capacity }, (_, index) => {
      const kind = index < match.paid_count ? 'paid' : index < match.held_count ? 'held' : 'free'
      return <span key={index} className={`match-place place-${kind}`} aria-hidden="true">{kind === 'paid' ? '✓' : kind === 'held' ? '…' : '+'}</span>
    })}
  </div>
}

export function MatchCard({ match }: { match: Match }) {
  return <article className="surface match-card">
    <div className="match-card-line"><MatchBadge status={match.status} /><span className="muted text-sm">{t("5 vs 5")}{match.is_sample ? ` · ${t("Sample")}` : ''}</span></div>
    <h2>{match.title}</h2>
    <p className="muted">{match.facility_name} · {t(match.city)}</p>
    <p className="match-when"><BookingTime slot={match} /></p>
    <MatchPlaces match={match} />
    <div className="match-card-line text-sm"><span className="muted">{match.paid_count}{t("/10 paid ·")} {match.held_count}{t("/10 held")}</span><strong>{match.remaining_places} {t("places left")}</strong></div>
    <div className="match-card-price"><span><strong>{money(match.price_per_player_kzt)}</strong> <small className="muted">{t("/ player")}</small></span>
      <Link className="button button-primary" to={`/matches/${match.id}`} aria-label={tf("View match: {0}", match.title)}>{t("View match")}</Link>
    </div>
  </article>
}

export function MatchPagination({ params, page }: { params: URLSearchParams; page: Pick<ResultPage<unknown>, 'next' | 'previous'> }) {
  if (!page.next && !page.previous) return null
  const current = Number(params.get('page') ?? '1')
  const link = (number: number) => {
    const query = new URLSearchParams(params)
    if (number <= 1) query.delete('page')
    else query.set('page', String(number))
    return '?' + query
  }
  return <nav className="pagination" aria-label={t("Match pages")}>
    {page.previous && <Link to={link(current - 1)} className="button button-outline">{t("Previous")}</Link>}
    <span>{t("Page")} {current}</span>
    {page.next && <Link to={link(current + 1)} className="button button-outline">{t("Next")}</Link>}
  </nav>
}
