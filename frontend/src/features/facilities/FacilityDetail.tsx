import { t, tf, validateMessage } from '../../shared/i18n'
import { FacilityReviewLink } from '../reviews/FacilityReviewLink'
import { MatchPreview } from '../matches/Discovery'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { calendarDay, money } from '../../shared/almaty'
import { Feedback, LocationPin } from '../../shared/Feedback'
import { useResource } from '../../shared/useResource'
import { DateControl, SlotStatus, SlotTime } from './Calendar'
import { VenueImage } from '../../shared/VenueImage'
import type { Calendar, Detail } from './types'

function Gallery({ detail }: { detail: Detail }) {
  const [index, setIndex] = useState(0)
  const photos = detail.photos.length ? detail.photos : [{ url: null, alt_text: '' }]
  const photo = photos[index] ?? photos[0]
  return <div className="gallery" aria-label={t("Venue gallery")}>
    <div className="gallery-main">
      <VenueImage key={photo.url} url={photo.url} alt={detail.is_sample ? t(photo.alt_text) : photo.alt_text} priority />
      {photos.length > 1 && <span className="gallery-count" aria-live="polite">{index + 1} / {photos.length}</span>}
    </div>
    {photos.length > 1 && <div className="gallery-strip">
      {photos.map((item, number) => <button key={number} className="gallery-thumb" type="button" onClick={() => setIndex(number)} aria-label={tf("Show image {0}: {1}", number + 1, detail.is_sample ? t(item.alt_text) : item.alt_text)} aria-pressed={index === number}>
        <VenueImage url={item.url} />
      </button>)}
    </div>}
  </div>
}

function Location({ detail }: { detail: Detail }) {
  const latitude = detail.latitude
  const longitude = detail.longitude
  const hasCoordinates = !detail.is_sample && latitude !== null && longitude !== null
  return <section className="surface detail-panel location-panel">
    <h2>{t("Location")}</h2>
    <p className="muted"><LocationPin /> {detail.address} · {t(detail.city.name)}</p>
    {hasCoordinates ? (
      <div className="action-row"><a className="button button-outline" href={`https://www.openstreetmap.org/?mlat=${latitude}&mlon=${longitude}#map=16/${latitude}/${longitude}`} target="_blank" rel="noopener noreferrer">{t("Open map (new tab)")}</a><a className="text-link" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">{t("© OpenStreetMap contributors")}</a></div>
    ) : <div className="location-art">
      <div className="location-caption"><LocationPin />
        <div><strong>{t(detail.city.name)}</strong><p>{detail.is_sample ? t("Illustrative location for a fictional venue") : t("Map coordinates unavailable")}</p></div>
      </div>
    </div>}
  </section>
}

function Schedule({ id, date }: { id: string; date: string }) {
  const { result, retry } = useResource<Calendar>(`/facilities/${id}/availability/?date=${encodeURIComponent(date)}`)
  const [selected, select] = useState<string | null>(null)
  if (result.status === 'loading') return <p className="schedule-notice muted" role="status">{t("Loading times…")}</p>
  if (result.status === 'error') return <Feedback title={t("Schedule unavailable")} error>
    <p>{Object.values(result.error.fields).flat().map(validateMessage).join(' ') || result.error.message}</p>
    <button className="button button-outline" onClick={retry}>{t("Try again")}</button>
  </Feedback>
  const slots = result.data.slots
  const selection = slots.find(slot => slot.id === selected && slot.bookable)
  if (!slots.length) return <p className="schedule-notice muted" role="status">{t("No published times for this date. Try another day.")}</p>
  return <>
    <div className="slot-grid" aria-label={t("Published times")}>
      {slots.map(slot => <button key={slot.id} type="button" className="slot-choice" disabled={!slot.bookable} aria-pressed={selection?.id === slot.id} onClick={() => select(slot.id === selected ? null : slot.id)}>
        <strong><SlotTime slot={slot} /></strong><SlotStatus state={slot.availability} />
      </button>)}
    </div>
    {selection && <div className="selection-card" role="status">
      <strong><SlotTime slot={selection} /> · {money(selection.total_price_kzt)}</strong>
      <p>{selection.duration_minutes} {t("minutes selected.")}</p>
      <Link className="button button-primary" to={`/facilities/${id}/reserve?date=${date}&slot=${selection.id}`}>{t("Review reservation")}</Link>
    </div>}
  </>
}

export function FacilityDetailPage() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const date = calendarDay(params.get('date'))
  const { result, retry } = useResource<Detail>(id ? `/facilities/${encodeURIComponent(id)}/` : null)
  if (result.status === 'loading') return <div className="detail-loading" role="status">
    <p>{t("Loading venue…")}</p><div className="skeleton" aria-hidden="true"><div /><span /><span /></div>
  </div>
  if (result.status === 'error') return <Feedback title={result.error.status === 404 ? t("Venue not found") : t("Venue unavailable")} error>
    <p>{result.error.status === 404 ? t("This venue may have been moved or unpublished.") : result.error.message}</p>
    {result.error.status !== 404 && <button className="button button-outline" onClick={retry}>{t("Try again")}</button>}
    <Link className="button button-outline" to="/facilities">{t("Back to venues")}</Link>
  </Feedback>
  const venue = result.data
  return <div className="facility-detail">
    <Link className="text-link back-link" to="/facilities">{t("All venues")}</Link>
    <div className="detail-heading">
      <div>
        <div className="flex flex-wrap gap-2">{venue.sports.map(sport => <span className="pill" key={sport.slug}>{t(sport.name)}</span>)}{venue.is_sample && <span className="pill pill-pending">{t("Sample venue")}</span>}</div>
        <h1>{venue.name}</h1>
        <p className="venue-address"><LocationPin /> {t(venue.city.name)} · {venue.address}</p>
      </div>
      <p className="venue-price">{money(venue.hourly_price_kzt)} <span>{t("base / hour")}</span></p>
    </div>
    <div className="detail-grid">
      <Gallery key={venue.id} detail={venue} />
      <section className="surface detail-panel availability-panel" aria-labelledby="availability-title">
        <div><span className="eyebrow">{t("ASIA / ALMATY")}</span><h2 id="availability-title">{t("Availability")}</h2></div>
        <p className="muted">{t("Daily hours ·")} {venue.opens_at}–{venue.closes_at}</p>
        <DateControl date={date} onChange={day => setParams({ date: day })} />
        <Schedule key={`${venue.id}-${date}`} id={venue.id} date={date} />
      </section>
      <div className="detail-flow">
        <section className="surface detail-panel">
          <h2>{t("About the venue")}</h2>
          <p className="muted preserve-lines">{venue.description || t("A venue description has not been provided.")}</p>
          <h3>{t("Amenities")}</h3>
          {venue.amenities.length
            ? <ul className="amenities">{venue.amenities.map((amenity, index) => <li key={index}>{amenity}</li>)}</ul>
            : <p className="muted">{t("Amenities have not been listed.")}</p>}
        </section>
        <Location detail={venue} />
        <FacilityReviewLink id={venue.id} />
        {venue.sports.some(sport => sport.slug === 'football') && <MatchPreview facilityId={venue.id} />}
      </div>
    </div>
  </div>
}
