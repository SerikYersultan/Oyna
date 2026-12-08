import { t, validateMessage } from '../../shared/i18n'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { almatyToday, money } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { Field } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import { BookingSkeleton, BookingTime } from '../bookings/BookingUI'
import type { Lookup } from '../facilities/types'
import { MatchBadge, MatchCard, MatchPagination, SandboxNotice } from './MatchUI'
import type { Match, ResultPage } from './types'

export function MatchPreview({ facilityId }: { facilityId?: string }) {
  const suffix = facilityId ? `&facility_id=${facilityId}` : ''
  const { result } = useResource<ResultPage<Match>>(`/matches/?page_size=3${suffix}`)
  return <section className="match-preview">
    <div className="section-heading"><div><span className="eyebrow">{t("NO TEAM? NO PROBLEM.")}</span><h2>{t("Open matches")}</h2></div>
      <Link className="text-link" to={`/matches${facilityId ? `?facility_id=${facilityId}` : ''}`}>{t("Browse matches")}</Link>
    </div>
    {result.status === 'ready' && result.data.results.length > 0 && <div className="match-preview-grid">
      {result.data.results.map(match => <Link to={`/matches/${match.id}`} key={match.id} className="surface match-preview-item">
        <MatchBadge status={match.status} /><strong>{match.title}</strong>
        <span className="muted">{match.facility_name} · <BookingTime slot={match} /></span>
        <span>{money(match.price_per_player_kzt)} {t("/ player ·")} {match.remaining_places} {t("places left")}</span>
      </Link>)}
    </div>}
    {result.status === 'ready' && !result.data.results.length && <p className="muted">{t("No open matches")} {facilityId ? t("at this venue") : t("are currently listed")}.</p>}
  </section>
}

export function DiscoveryPage() {
  const [params, setParams] = useSearchParams()
  const cities = useResource<Lookup[]>('/cities/')
  const { result, retry } = useResource<ResultPage<Match>>(`/matches/?${params}`)
  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next = new URLSearchParams()
    for (const [key, value] of new FormData(event.currentTarget)) if (value) next.set(key, String(value))
    if (params.has('facility_id')) next.set('facility_id', params.get('facility_id')!)
    setParams(next)
  }
  return <section className="match-page">
    <div className="page-intro"><span className="eyebrow">{t("KAZAKHSTAN / FIVE-A-SIDE")}</span><h1>{t("Open matches")}</h1>
      <p className="muted">{t("Find a football match and reserve a place for yourself.")}</p></div>
    <SandboxNotice />
    <form className="surface search-panel match-filter" onSubmit={filter} aria-label={t("Filter open matches")} key={params.toString()}>
      <Field label={t("City")}>{id => <select id={id} name="city" key={cities.result.status} defaultValue={params.get('city') ?? ''}>
        <option value="">{t("All cities")}</option>
        {cities.result.status === 'ready' && cities.result.data.map(city => <option value={city.slug} key={city.id}>{t(city.name)}</option>)}
      </select>}</Field>
      <Field label={t("Match date (Almaty)")}>{id => <input id={id} name="date" type="date" min={almatyToday()} defaultValue={params.get('date') ?? ''} />}</Field>
      <div className="action-row">
        <Link className="button button-outline" to="/matches" onClick={event => event.currentTarget.closest('form')?.reset()}>{t("Reset")}</Link>
        <button className="button button-forest" type="submit">{t("Apply filters")}</button>
      </div>
    </form>
    {result.status === 'loading' && <BookingSkeleton label={t("Loading open matches…")} />}
    {result.status === 'error' && <Feedback title={t("Could not load matches")} error>
      <p>{Object.values(result.error.fields).flat().map(validateMessage).join(' ') || result.error.message}</p>
      <button className="button button-outline" onClick={retry}>{t("Try again")}</button><Link className="button button-outline" to="/matches">{t("Clear filters")}</Link>
    </Feedback>}
    {result.status === 'ready' && (result.data.results.length ? <>
      <p className="result-count" role="status">{result.data.count} {result.data.count === 1 ? t("match") : t("matches")}</p>
      <div className="match-grid">{result.data.results.map(match => <MatchCard key={match.id} match={match} />)}</div>
      <MatchPagination page={result.data} params={params} />
    </> : <Feedback title={t("No open matches found")}><p>{t("Try a different date or city.")}</p>
      <Link className="button button-outline" to="/matches">{t("Clear filters")}</Link>
    </Feedback>)}
  </section>
}
