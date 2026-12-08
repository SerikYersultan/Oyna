import { t } from '../../shared/i18n'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Feedback } from '../../shared/Feedback'
import { Field } from '../../shared/Form'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { CommunityHeading, CommunityShell, PlayerCard, TeamCard, useTaxonomy } from './CommunityUI'
import { days, human, levels, periods } from './types'
import type { Page, Profile, Team } from './types'

export const queryKeys = ['q', 'city', 'sport', 'level', 'availability'] as const

export function DirectoryPagination<T>({ result, params }: { result: Page<T>; params: URLSearchParams }) {
  if (!result.next && !result.previous) return null
  const page = Number(params.get('page') ?? '1')
  const href = (number: number) => {
    const nextParams = new URLSearchParams(params)
    if (number > 1) nextParams.set('page', String(number))
    else nextParams.delete('page')
    return '?' + nextParams
  }
  return <nav className="pagination" aria-label={t("Result pages")}>
    {result.previous && <Link className="button button-outline" to={href(page - 1)}>{t("Previous")}</Link>}
    <span>{t("Page")} {page}</span>
    {result.next && <Link className="button button-outline" to={href(page + 1)}>{t("Next")}</Link>}
  </nav>
}

export function DirectoryFilters({ params, submit, label = 'Search by name' }: {
  params: URLSearchParams; submit: (filters: URLSearchParams) => void; label?: string
}) {
  const { cities, sports } = useTaxonomy()
  const [value, setValue] = useState(Object.fromEntries(queryKeys.map(key => [key, params.get(key) ?? ''])))
  const set = (name: string, input: string) => setValue(previous => ({ ...previous, [name]: input }))
  const listError = cities.result.status === 'error' || sports.result.status === 'error'
  return <form className="surface community-filters" onSubmit={event => {
    event.preventDefault()
    submit(new URLSearchParams(Object.entries(value).map(([key, val]) => [key, val.trim()]).filter(([, val]) => val)))
  }}>
    <Field label={label}>{id => <input id={id} value={value.q} maxLength={80} onChange={e => set('q', e.target.value)} />}</Field>
    <Field label={t("City")}>{id => <select id={id} value={value.city} onChange={e => set('city', e.target.value)}>
      <option value="">{t("Any city")}</option>
      {cities.result.status === 'ready' && cities.result.data.map(city => <option key={city.slug} value={city.slug}>{t(city.name)}</option>)}
    </select>}</Field>
    <Field label={t("Sport")}>{id => <select id={id} value={value.sport} onChange={e => set('sport', e.target.value)}>
      <option value="">{t("Any sport")}</option>
      {sports.result.status === 'ready' && sports.result.data.map(sport => <option key={sport.slug} value={sport.slug}>{t(sport.name)}</option>)}
    </select>}</Field>
    <Field label={t("Playing level")}>{id => <select id={id} value={value.level} onChange={e => set('level', e.target.value)}>
      <option value="">{t("Any level")}</option>{levels.map(level => <option key={level} value={level}>{human(level)}</option>)}
    </select>}</Field>
    <Field label={t("Availability")}>{id => <select id={id} value={value.availability} onChange={e => set('availability', e.target.value)}>
      <option value="">{t("Any time")}</option>
      {days.map((day, index) => <optgroup label={day} key={day}>
        {periods.map(period => <option value={`${index}-${period}`} key={period}>{day} {period}</option>)}
      </optgroup>)}
    </select>}</Field>
    <div className="action-row">
      <button type="submit" className="button button-primary">{t("Apply filters")}</button>
      <button type="button" className="button button-outline" onClick={() => {
        setValue(Object.fromEntries(queryKeys.map(key => [key, ''])))
        submit(new URLSearchParams())
      }}>{t("Reset")}</button>
    </div>
    {listError && <p className="message message-error" role="alert">{t("City and sport filters are unavailable.")} <button type="button" className="text-link" onClick={() => { cities.retry(); sports.retry() }}>{t("Retry filters")}</button></p>}
  </form>
}

function PlayerDirectory({ query }: { query: URLSearchParams }) {
  const players = useResource<Page<Profile>>(`/community/players/?${query}`)
  return <ResourcePanel resource={players} label={t("players")}>{result => result.results.length ?
    <><p className="directory-count">{result.count} {result.count === 1 ? t("player") : t("players")}</p>
      <div className="community-grid">{result.results.map(player => <PlayerCard key={player.id} player={player} />)}</div>
      <DirectoryPagination result={result} params={query} /></> :
    <Feedback title={t("No players found")}><p>{t("Try changing the filters.")}</p></Feedback>}
  </ResourcePanel>
}

function TeamDirectory({ query }: { query: URLSearchParams }) {
  const teams = useResource<Page<Team>>(`/community/teams/?${query}`)
  return <ResourcePanel resource={teams} label={t("teams")}>{result => result.results.length ?
    <><p className="directory-count">{result.count} {result.count === 1 ? t("team") : t("teams")}</p>
      <div className="community-grid">{result.results.map(team => <TeamCard key={team.id} team={team} />)}</div>
      <DirectoryPagination result={result} params={query} /></> :
    <Feedback title={t("No teams found")}><p>{t("Try changing the filters.")}</p></Feedback>}
  </ResourcePanel>
}

export function CommunityPage({ kind }: { kind: 'players' | 'teams' }) {
  const { session } = useSession()
  const player = session.status === 'authenticated' && session.user.role === 'PLAYER'
  const [query, setQuery] = useSearchParams()
  const filterKey = queryKeys.map(key => query.get(key)).join('|')
  return <CommunityShell>
    <CommunityHeading label={t("OYNA / COMMUNITY")} title={kind === 'teams' ? t("Find your team") : t("Find people to play with")}>
      <p>{kind === 'teams' ? t("Browse clubs by sport, city and playing level.") : t("Meet players who share your sport, schedule and playing level.")}</p>
      {player && <Link className="button button-primary" to={kind === 'teams' ? '/community/teams/new' : '/community/profile'}>{kind === 'teams' ? t("Create a team") : t("Edit my player profile")}</Link>}
    </CommunityHeading>
    <DirectoryFilters key={kind + filterKey} params={query} submit={setQuery} />
    {kind === 'teams' ? <TeamDirectory query={query} /> : <PlayerDirectory query={query} />}
  </CommunityShell>
}
