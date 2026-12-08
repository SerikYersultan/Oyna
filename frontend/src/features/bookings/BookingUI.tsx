import { t } from '../../shared/i18n'
import { almatyDate, displayDay, localTime } from '../../shared/almaty'
import { VenueImage } from '../../shared/VenueImage'
import { SlotTime } from '../facilities/Calendar'
import type { Booking, Period } from './types'

export const periodLabels: Record<Period, string> = {
  upcoming: 'Upcoming', completed: 'Completed', cancelled: 'Cancelled',
}

export function BookingPhoto({ url, className }: { url: string | null; className?: string }) {
  return <VenueImage className={className} url={url} />
}

export function BookingStatus({ booking }: { booking: Booking }) {
  const label = booking.period === 'upcoming' ? 'Confirmed' : periodLabels[booking.period]
  return <span className={`pill booking-status-${booking.period}`}>{t(label)}</span>
}

export function BookingTime({ slot, year = false }: {
  slot: Pick<Booking, 'starts_at' | 'ends_at'>; year?: boolean
}) {
  const day = almatyDate(new Date(slot.starts_at))
  return <>{displayDay(day)}{year ? ` ${day.slice(0, 4)}` : ''} · <SlotTime slot={slot} /></>
}

export function CancellationDeadline({ timestamp }: { timestamp: string }) {
  return <>{displayDay(almatyDate(new Date(timestamp)))} {t("at")} {localTime(timestamp)} {t("Almaty time")}</>
}

export function BookingSkeleton({ label, compact = false }: { label: string; compact?: boolean }) {
  return <div className={`booking-skeleton ${compact ? 'booking-skeleton-compact' : ''}`} role="status">
    <span className="sr-only">{t(label)}</span>
    <div className="skeleton" aria-hidden="true"><div /><span /><span /></div>
    {!compact && <div className="skeleton" aria-hidden="true"><span /><span /><span /></div>}
  </div>
}
