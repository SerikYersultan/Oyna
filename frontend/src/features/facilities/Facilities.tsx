import { t, tf } from '../../shared/i18n'
import { MatchPreview } from '../matches/Discovery'
import { useEffect, useRef } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { money } from '../../shared/almaty'
import { Feedback, LocationPin } from '../../shared/Feedback'
import { RequestError } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import { Search, searchKeys } from './Search'
import type { Facility, Lookup, Page } from './types'

import { VenueImage } from '../../shared/VenueImage'

function FacilityCard({ venue, date, priority }: { venue: Facility; date: string | null; priority: boolean }) {
  const to = `/facilities/${venue.id}${date ? `?date=${encodeURIComponent(date)}` : ''}`
  const football = venue.sports.some(sport => sport.slug === 'football')
  return (
    <article className="venue-card">
      <Link to={to} tabIndex={-1} aria-hidden="true" className="venue-image">
        <VenueImage url={venue.cover_photo_url} priority={priority} />
      </Link>
      <div className="venue-body">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <div className="flex flex-wrap gap-2">{venue.sports.map((sport) => <span className="pill" key={sport.slug}>{t(sport.name)}</span>)}</div>
          {venue.is_sample && <span className="sample-tag">{t("Sample venue")}</span>}
        </div>
        <h3>{venue.name}</h3>
        <p className="venue-address"><LocationPin /> <span>{t(venue.city.name)} · {venue.address}</span></p>
        <div className="venue-actions">
          <p className="venue-price">{money(venue.hourly_price_kzt)} <span>{t("base / hour")}</span></p>
          <Link className="button button-outline" to={to} aria-label={tf(football ? "View pitch: {0}" : "View venue: {0}", venue.name)}>{t(football ? "View pitch" : "View venue")}</Link>
        </div>
      </div>
    </article>
  )
}

function VenueList({ params, featured = false }: { params: URLSearchParams; featured?: boolean }) {
  const candidate = Number(params.get('page') ?? '1')
  const page = Number.isSafeInteger(candidate) && candidate > 0 ? candidate : 1
  const search = new URLSearchParams()
  for (const key of searchKeys) {
    const value = params.get(key)
    if (value) search.set(key, value)
  }
  search.set('page', String(page))
  if (featured) search.set('page_size', '3')
  const { result, retry } = useResource<Page>(`/facilities/?${search}`)
  const filtered = searchKeys.some((key) => params.has(key) && key !== 'sort')
  function pageLink(index: number) {
    const query = new URLSearchParams(params)
    if (index === 1) query.delete('page')
    else query.set('page', String(index))
    return `/facilities${query.size ? '?' + query : ''}`
  }
  if (result.status === 'error') {
    return (
      <Feedback title={t("Could not load venues")} error>
        {result.error.status === 400 ? <RequestError error={result.error} /> : <p>{result.error.message}</p>}
        {result.error.status !== 400 && <button className="button button-outline" onClick={retry}>{t("Try again")}</button>}
        {filtered && <Link className="button button-outline" to="/facilities">{t("Clear filters")}</Link>}
        {page > 1 && <Link className="button button-outline" to={pageLink(1)}>{t("First page")}</Link>}
      </Feedback>
    )
  }
  if (result.status === 'loading') {
    return (
      <div role="status">
        <span className="sr-only">{t("Loading venues…")}</span>
        <div className="venue-grid" aria-hidden="true">
          {[1, 2, 3].map((item) => <div className="skeleton" key={item}><div /><span /><span /></div>)}
        </div>
      </div>
    )
  }
  const { results, next, previous, count } = result.data
  if (results.length === 0) {
    return <Feedback title={t("No venues to show")}>
      <p>{filtered ? t("No venues match these filters. Try a different date, price, or search term.") : t("There are no published facilities at the moment. Check back later.")}</p>
      {filtered && <Link className="button button-outline" to="/facilities">{t("Clear filters")}</Link>}
    </Feedback>
  }
  return (
    <>
      {!featured && <p className="result-count" role="status">{count} {count === 1 ? t("venue") : t("venues")}</p>}
      <div className="venue-grid">{results.map((venue, index) => <FacilityCard key={venue.id} venue={venue} date={params.get('date')} priority={index === 0} />)}</div>
      {!featured && (previous || next) && <nav className="pagination" aria-label={t("Catalog pages")}>
        {previous && <Link className="button button-outline" to={pageLink(page - 1)}>{t("Previous")}</Link>}
        <span>{t("Page")} {page}</span>
        {next && <Link className="button button-outline" to={pageLink(page + 1)}>{t("Next")}</Link>}
      </nav>}
    </>
  )
}

export function CatalogPage() {
  const [params] = useSearchParams()
  const sports = useResource<Lookup[]>('/sports/')
  const location = useLocation()
  const results = useRef<HTMLElement>(null)
  useEffect(() => {
    if (location.state?.focusCatalogResults && window.matchMedia('(max-width: 768px)').matches) {
      results.current?.focus({ preventScroll: true })
    }
  }, [location])
  const formKey = searchKeys.map(key => params.get(key) ?? '').join('|')
  return (
    <section className="catalog">
      <div className="page-intro">
        <span className="eyebrow">{t("KAZAKHSTAN / SPORTS")}</span>
        <h1>{t("Sports venues")}</h1>
        <p className="muted">{t("Compare sports venues, hourly prices and available times.")}</p>
      </div>
      <Search key={formKey} params={params} sports={sports} />
      <section ref={results} tabIndex={-1} aria-labelledby="catalog-venue-heading">
        <h2 id="catalog-venue-heading" className="sr-only">{t("Venue results")}</h2>
        <VenueList params={params} />
      </section>
      {(!params.get('sport') || params.get('sport') === 'football') && <MatchPreview />}
    </section>
  )
}

export function HomePage({ showOwnerCta }: { showOwnerCta: boolean }) {
  const params = new URLSearchParams()
  const sports = useResource<Lookup[]>('/sports/')
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow hero-eyebrow"><span aria-hidden="true" /> {t("KAZAKHSTAN / SPORTS COMMUNITY")}</span>
          <h1>{t("Find your pitch.")}<br /><strong>{t("Find your people.")}</strong></h1>
          <p>{t("Find a venue for your next game, join open football matches or meet local teammates.")}</p>
          <div className="action-row">
            <Link className="button button-primary" to="/facilities">{t("Find a venue")}</Link>
            <Link className="button hero-secondary" to="/matches">{t("Join a match")}</Link>
            <Link className="button hero-secondary" to="/community/teams">{t("Find a team")}</Link>
          </div>
        </div>
      </section>
      <Search compact params={params} sports={sports} />
      <section className="home-venues" aria-labelledby="home-venues-title">
        <div className="section-heading">
          <div><span className="eyebrow">{t("WHERE TO PLAY")}</span><h2 id="home-venues-title">{t("Explore sports venues")}</h2></div>
          <Link className="text-link" to="/facilities">{t("All venues")}</Link>
        </div>
        <SportLinks sports={sports} />
        <VenueList params={params} featured />
      </section>
      <MatchPreview />
      {showOwnerCta && <section className="owner-cta">
        <div><h2>{t("Own a sports venue?")}</h2><p>{t("Create an Oyna venue owner account.")}</p></div>
        <Link className="button button-primary" to="/register?role=owner">{t("Create owner account")}</Link>
      </section>}
    </>
  )
}

function SportLinks({ sports }: { sports: ReturnType<typeof useResource<Lookup[]>> }) {
  if (sports.result.status !== 'ready') return null
  return <nav className="sport-strip" aria-label={t('Browse sports')}>
    {sports.result.data.map(sport => <Link key={sport.slug} className="pill" to={`/facilities?sport=${sport.slug}`}>{t(sport.name)}</Link>)}
  </nav>
}
