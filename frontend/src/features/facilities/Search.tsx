import { t } from '../../shared/i18n'
import { useId, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { almatyToday } from '../../shared/almaty'
import { Field } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import type { Lookup } from './types'

export const searchKeys = ['q', 'city', 'sport', 'min_price_kzt', 'max_price_kzt', 'date', 'available', 'sort'] as const

export function Search({ params, compact = false, sports }: { params: URLSearchParams; compact?: boolean; sports: ReturnType<typeof useResource<Lookup[]>> }) {
  const navigate = useNavigate()
  const cities = useResource<Lookup[]>(compact ? null : '/cities/')
  const filterId = useId()
  const [expanded, setExpanded] = useState(false)
  const activeCount = searchKeys.filter(key => key !== 'q' && params.get(key)).length
  const defaults = (name: string) => params.get(name) ?? ''

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next = new URLSearchParams()
    for (const [name, value] of new FormData(event.currentTarget)) {
      const trimmed = String(value).trim()
      if (trimmed && trimmed !== 'recommended') next.set(name, trimmed)
    }
    setExpanded(false)
    navigate(next.size ? `/facilities?${next}` : '/facilities', { state: { focusCatalogResults: !compact } })
  }

  return (
    <form className={`surface search-panel ${compact ? 'search-compact' : ''}`} onSubmit={submit} onInvalid={event => {
      const input = event.target
      if (!compact && !expanded && input instanceof HTMLElement && input.closest('.catalog-filter-content')) {
        setExpanded(true)
        requestAnimationFrame(() => input.focus())
      }
    }} aria-label={t("Find venues")}>
      <div className={compact ? "search-fields" : "catalog-search-row"}>
        <Field label={t("Search venue")}>{id => <input id={id} name="q" maxLength={120} placeholder={t("Name or district")} defaultValue={defaults('q')} />}</Field>
        {!compact && <div className="catalog-search-controls">
          <button className="button button-forest" type="submit">{t("Search venues")}</button>
          <button className="button button-outline" type="button" aria-expanded={expanded} aria-controls={filterId} onClick={() => setExpanded(value => !value)}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16M8 5v4m7 1v4m-6 1v4" /></svg>
            {t("Advanced filters")}{activeCount > 0 && <span className="filter-count">{activeCount}</span>}
          </button>
        </div>}
      </div>
      <div id={filterId} className={compact ? "search-compact-extra" : `catalog-filter-content ${expanded ? "catalog-filters-open" : ""}`}>
      <div className="search-fields">
        {!compact && <Field label={t("City")}>{id => <select id={id} name="city" defaultValue={defaults('city')} key={cities.result.status}>
          <option value="">{t("All cities")}</option>
          {cities.result.status !== 'ready' && defaults('city') && <option value={defaults('city')}>{defaults('city')}</option>}
          {cities.result.status === 'ready' && cities.result.data.map(city => <option value={city.slug} key={city.id}>{t(city.name)}</option>)}
        </select>}</Field>}
        <Field label={t("Sport")}>{id => <select id={id} name="sport" defaultValue={defaults('sport')} key={sports.result.status}>
          <option value="">{t("All sports")}</option>
          {sports.result.status !== 'ready' && defaults('sport') && <option value={defaults('sport')}>{defaults('sport')}</option>}
          {sports.result.status === 'ready' && sports.result.data.map(sport => <option value={sport.slug} key={sport.id}>{t(sport.name)}</option>)}
        </select>}</Field>
        {!compact && <Field label={t("Min hourly price (₸)")}>{id => <input id={id} name="min_price_kzt" type="number" min="0" max="2147483647" placeholder={t("Any minimum")} defaultValue={defaults('min_price_kzt')} />}</Field>}
        <Field label={t("Max hourly price (₸)")}>{id => <input id={id} name="max_price_kzt" type="number" min="0" max="2147483647" placeholder={t("Any maximum")} defaultValue={defaults('max_price_kzt')} />}</Field>
        {!compact && <>
          <Field label={t("Date (Almaty)")}>{id => <input id={id} name="date" type="date" min={almatyToday()} defaultValue={defaults('date')} />}</Field>
          <Field label={t("Availability")}>{id => <select id={id} name="available" defaultValue={defaults('available')}>
            <option value="">{t("Any scheduled slots")}</option><option value="true">{t("Has available slots")}</option><option value="false">{t("Fully unavailable")}</option>
          </select>}</Field>
          <Field label={t("Sort by")}>{id => <select id={id} name="sort" defaultValue={defaults('sort')}>
            <option value="recommended">{t("Recommended")}</option><option value="price_asc">{t("Lowest price")}</option>
            <option value="price_desc">{t("Highest price")}</option><option value="name">{t("Venue name")}</option>
          </select>}</Field>
        </>}
        {compact && <button className="button button-forest" type="submit">{t("Search venues")}</button>}
      </div>
      {(cities.result.status === 'error' || sports.result.status === 'error') && <div className="message message-error" role="alert">
        {t("Filter options could not load.")} <button type="button" className="text-link" onClick={() => { cities.retry(); sports.retry() }}>{t("Retry options")}</button>
      </div>}
      {!compact && <div className="search-actions">
        <Link className="button button-outline" to="/facilities" state={{ focusCatalogResults: true }} onClick={event => { event.currentTarget.closest('form')?.reset(); setExpanded(false) }}>{t("Reset filters")}</Link>
        <button className="button button-forest" type="submit">{t("Apply filters")}</button>
      </div>}
      </div>
    </form>
  )
}
