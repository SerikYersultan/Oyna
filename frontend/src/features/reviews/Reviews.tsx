import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { Feedback } from '../../shared/Feedback'
import { Field, RequestError } from '../../shared/Form'
import { dateTime, locale, t } from '../../shared/i18n'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import type { Page } from '../community/types'
import type { Detail } from '../facilities/types'
import { OpsDialog, PageLinks, StatusPill } from '../operations/Controls'
import { FeedbackDialog } from './FacilityReviewLink'
import type { Action } from './FacilityReviewLink'

type Review = {
  id: string; rating: number; text: string; state: 'VISIBLE' | 'HIDDEN' | 'REMOVED'; author: string | null
  owner_reply: string; created_at: string; edited_at: string | null; is_sample: boolean
}
type Own = Pick<Review, 'id' | 'rating' | 'text' | 'state'>
type Booking = { booking_id: string; starts_at: string; review: Own | null }
type Reviews = Page<Review> & {
  summary: { average: number | null; count: number; distribution: Record<string, number> }
  can_reply: boolean
}
function Stars({ rating }: { rating: number }) {
  return <span className="review-stars" role="img" aria-label={`${rating} / 5`}><span aria-hidden="true">{'★'.repeat(rating)}<span className="review-star-empty">{'☆'.repeat(5 - rating)}</span></span></span>
}

function Summary({ data }: { data: Reviews['summary'] }) {
  const average = data.average === null ? '—' : new Intl.NumberFormat(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(data.average)
  return <section className="surface review-summary">
    <div><span className="eyebrow">{t('Verified reviews')}</span><p className="review-average">{average}<small> / 5</small></p>
      <p className="muted">{data.count} {t(data.count === 1 ? 'review' : 'reviews')}</p></div>
    <dl className="review-distribution">{[5, 4, 3, 2, 1].map(rating => <div key={rating}>
      <dt>{rating} ★</dt><dd><progress max={data.count || 1} value={data.distribution[rating] ?? 0}
        aria-label={`${rating} / 5`} /><span>{data.distribution[rating] ?? 0}</span></dd>
    </div>)}</dl>
  </section>
}

function Editor({ booking, close, done }: { booking: Booking; close: () => void; done: () => void }) {
  const request = useMutation()
  const [rating, setRating] = useState(booking.review?.rating ?? 0)
  return <OpsDialog title={t(booking.review ? 'Edit review' : 'Write a review')} close={close} pending={request.busy}>
    <form onSubmit={async event => {
      event.preventDefault()
      const text = String(new FormData(event.currentTarget).get('text'))
      const result = await request.submit(booking.review ? `/reviews/${booking.review.id}/` : '/reviews/',
        booking.review ? { rating, text } : { rating, text, booking_id: booking.booking_id },
        { method: booking.review ? 'PATCH' : 'POST' })
      if (result) done()
    }}>
      <fieldset className="review-rating"><legend>{t('Rating')}</legend>
        {[1, 2, 3, 4, 5].map(value => <label key={value}><input type="radio" name="rating" value={value} checked={rating === value}
          onChange={() => setRating(value)} required />{value} ★</label>)}</fieldset>
      <Field label={t("Written feedback (optional)")}>{id => <textarea id={id} name="text" rows={4} maxLength={1000}
        defaultValue={booking.review?.text ?? ''} />}</Field>
      <RequestError error={request.error} />
      <div className="action-row dialog-actions"><button type="button" className="button button-outline" data-dialog-initial onClick={close}>{t('Cancel')}</button>
        <button type="submit" className="button button-primary" disabled={request.busy || !rating}>{t('Save review')}</button></div>
    </form>
  </OpsDialog>
}

function RemoveReview({ review, close, done }: { review: Own; close: () => void; done: () => void }) {
  const request = useMutation()
  return <OpsDialog title={t('Remove this review?')} close={close} pending={request.busy}>
    <p className="muted">{t('The review will no longer count toward the facility rating. Removal is final.')}</p>
    <RequestError error={request.error} />
    <div className="action-row dialog-actions"><button type="button" data-dialog-initial className="button button-outline" onClick={close}>{t('Cancel')}</button>
      <button type="button" className="button button-danger" disabled={request.busy} onClick={async () => {
        const result = await request.submit(`/reviews/${review.id}/`, undefined, { method: 'DELETE' })
        if (result) done()
      }}>{t('Remove review')}</button></div>
  </OpsDialog>
}

function ReviewsContent({ id }: { id: string }) {
  const { session } = useSession()
  const [query, setQuery] = useSearchParams()
  const sort = query.get('sort') ?? 'newest'
  const reviews = useResource<Reviews>(`/facilities/${id}/reviews/?sort=${encodeURIComponent(sort)}&page=${encodeURIComponent(query.get('page') ?? '1')}`)
  const facility = useResource<Detail>(`/facilities/${id}/`)
  const user = session.status === 'authenticated' ? session.user : null
  const mine = useResource<Page<Booking>>(user?.role === 'PLAYER' ? `/reviews/?facility=${id}&page=${encodeURIComponent(query.get('my_page') ?? '1')}` : null)
  const [editing, edit] = useState<Booking | null>(null)
  const [removing, remove] = useState<Own | null>(null)
  const [feedback, setFeedback] = useState<Action | null>(null)
  const [notice, setNotice] = useState('')
  function changed(message: string) {
    edit(null); remove(null); setFeedback(null); setNotice(t(message)); reviews.retry()
    if (user?.role === 'PLAYER') mine.retry()
  }
  return <section className="booking-shell ops-page">
    <Link to={`/facilities/${id}`} className="text-link back-link">{t('Back to venue')}</Link>
    <div className="booking-heading"><span className="eyebrow">{t("OYNA /")} {t('Verified reviews')}</span><h1>{t('Facility reviews')}</h1>
      {facility.result.status === 'ready' && <p className="muted">{facility.result.data.name}</p>}
      <p className="muted">{t('Reviews verify a completed reservation. Attendance is not tracked.')}</p></div>
    {notice && <p className="message" role="status">{t(notice)}</p>}
    {user?.role === 'PLAYER' && <ResourcePanel label={t('review eligibility')} resource={mine}>{data => <section className="surface ops-panel">
      <div className="ops-heading"><h2>{t('Your reviews')}</h2><p>{t('A completed reservation qualifies for one review per eligible player.')}</p></div>
      {data.results.length ? <ul className="review-eligible">{data.results.map(row => <li key={row.booking_id}>
        <div><strong>{dateTime(row.starts_at)}</strong>{row.review && <StatusPill value={row.review.state} />}</div>
        <div className="action-row">{row.review?.state !== 'REMOVED' && <button className="button button-outline" onClick={() => edit(row)}>
          {t(row.review ? 'Edit review' : 'Write a review')}</button>}
          {row.review && row.review.state !== 'REMOVED' && <button className="text-link" onClick={() => remove(row.review)}>{t('Remove review')}</button>}</div>
      </li>)}</ul> : <p className="ops-empty">{t('You have no eligible completed reservations at this venue.')}</p>}
      {(data.next || data.previous) && <div className="action-row">
        {data.previous && <button className="button button-outline" onClick={() => setQuery(old => { old.set('my_page', String(Number(old.get('my_page') || 1) - 1)); return old })}>{t('Previous reservations')}</button>}
        {data.next && <button className="button button-outline" onClick={() => setQuery(old => { old.set('my_page', String(Number(old.get('my_page') || 1) + 1)); return old })}>{t('More reservations')}</button>}
      </div>}
    </section>}</ResourcePanel>}
    <ResourcePanel label={t('reviews')} resource={reviews}>{data => <>
      <Summary data={data.summary} />
      <div className="review-sort"><Field label={t("Sort reviews")}>{id => <select id={id} value={sort} onChange={event => setQuery({ sort: event.target.value })}>
        <option value="newest">{t('Newest')}</option><option value="highest">{t('Highest rating')}</option><option value="lowest">{t('Lowest rating')}</option>
      </select>}</Field></div>
      {data.results.length ? <div className="review-list">{data.results.map(row =>
        <article className="surface ops-panel review-card" key={row.id}>
          <div className="section-heading"><div><h2>{row.author ?? t('Verified player')}</h2>
            <p className="muted">{dateTime(row.created_at, { dateStyle: 'medium' })}{row.is_sample ? ` · ${t('Demo review')}` : ''}</p></div><Stars rating={row.rating} /></div>
          {row.text && <p className="preserve-lines">{row.text}</p>}
          {row.owner_reply && <blockquote className="review-reply"><span className="eyebrow">{t('Owner response')}</span><p className="preserve-lines">{row.owner_reply}</p></blockquote>}
          <div className="action-row">{user && <button className="text-link" onClick={() => setFeedback({ kind: 'report', id: row.id })}>{t('Report review')}</button>}
            {data.can_reply && <button className="button button-outline" onClick={() => setFeedback({ kind: 'reply', id: row.id, initial: row.owner_reply })}>{t('Respond')}</button>}</div>
        </article>)}</div> : <Feedback title={t('No verified reviews yet')} />}
      <PageLinks value={data} query={query} />
    </>}</ResourcePanel>
    {editing && <Editor booking={editing} close={() => edit(null)} done={() => changed('Review saved.')} />}
    {removing && <RemoveReview review={removing} close={() => remove(null)} done={() => changed('Review removed.')} />}
    {feedback && <FeedbackDialog action={feedback} close={() => setFeedback(null)} done={() => changed(feedback.kind === 'reply' ? 'Response saved.' : 'Report sent.')} />}
  </section>
}

export function ReviewsPage() {
  const { id } = useParams()
  return id ? <ReviewsContent key={id} id={id} /> : null
}

