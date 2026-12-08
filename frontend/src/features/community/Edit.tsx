import { t } from '../../shared/i18n'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Field } from '../../shared/Form'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { PlayerAccess } from '../bookings/History'
import { CommunityShell, MutationFeedback, useTaxonomy } from './CommunityUI'
import { days, human, levels, periods, positions } from './types'
import type { Preferences, Profile, Team, TeamDetail } from './types'

const blankTeam = { name: '', description: '', city: '', sport: '', level: '', positions: [], availability: [], recruiting: true } satisfies Partial<Team>

function toggle(list: string[], value: string, checked: boolean) {
  return checked ? [...list, value] : list.filter(item => item !== value)
}

function PreferenceFields({ value, change }: { value: Preferences; change: (value: Partial<Preferences>) => void }) {
  return <>
    <Field label={t("Playing level")}>{id => <select value={value.level} id={id} onChange={e => change({ level: e.target.value as Preferences['level'] })}>
      <option value="">{t("Unspecified")}</option>{levels.map(level => <option key={level} value={level}>{human(level)}</option>)}
    </select>}</Field>
    <fieldset className="community-options">
      <legend>{t("Preferred positions")}</legend>
      <div className="community-checks">{positions.map(position => <label key={position}>
        <input type="checkbox" checked={value.positions.includes(position)} onChange={e => change({ positions: toggle(value.positions, position, e.target.checked) })} />{human(position)}
      </label>)}</div>
    </fieldset>
    <fieldset className="community-options">
      <legend>{t("Weekly availability")}</legend>
      <p className="field-hint">{t("Almaty time. Morning 06:00–12:00 · Afternoon 12:00–18:00 · Evening 18:00–24:00.")}</p>
      <div className="availability-grid">{days.map((day, index) => <div className="availability-row" key={day}>
        <strong>{t(day)}</strong>
        {periods.map(period => {
          const key = `${index}-${period}`
          return <label key={key}><input aria-label={`${day} ${period}`} type="checkbox" checked={value.availability.includes(key)}
            onChange={e => change({ availability: toggle(value.availability, key, e.target.checked) })} />{human(period)}</label>
        })}
      </div>)}</div>
    </fieldset>
  </>
}

function ProfileForm({ initial }: { initial: Profile }) {
  const [profile, setProfile] = useState(initial)
  const patch = (value: Partial<Profile>) => setProfile(previous => ({ ...previous, ...value }))
  const { cities, sports } = useTaxonomy()
  const mutation = useMutation()
  return <form className="surface community-form" onSubmit={async event => {
    event.preventDefault()
    const { display_name, city, sports, level, positions, availability, about, avatar, is_public, show_details } = profile
    await mutation.submit<Profile>('/community/players/me/', { display_name, city, sports, level, positions, availability, about, avatar, is_public, show_details }, { method: 'PUT', notice: 'Player profile saved.' })
  }}>
    <fieldset disabled={mutation.busy} className="community-form-fields">
      <h2>{t("Player information")}</h2>
      <div className="community-pair">
        <Field label={t("Display name")}>{id => <input id={id} required maxLength={80} value={profile.display_name} onChange={e => patch({ display_name: e.target.value })} />}</Field>
        <Field label={t("City")}>{id => <select id={id} value={profile.city ?? ''} onChange={e => patch({ city: e.target.value || null })}>
          <option value="">{t("Unspecified")}</option>
          {cities.result.status === 'ready' && cities.result.data.map(city => <option value={city.slug} key={city.slug}>{t(city.name)}</option>)}
        </select>}</Field>
      </div>
      <div className="community-pair">
        <Field label={t("About you")}>{id => <textarea id={id} rows={3} maxLength={500} value={profile.about} onChange={e => patch({ about: e.target.value })} />}</Field>
        <Field label={t("Avatar style")}>{id => <select id={id} value={profile.avatar} onChange={e => patch({ avatar: e.target.value })}>
          <option value="">{t("Default initials")}</option><option value="mint">{t("Mint")}</option><option value="sky">{t("Sky")}</option><option value="violet">{t("Violet")}</option>
        </select>}</Field>
      </div>
      <fieldset className="community-options"><legend>{t("Preferred sports")}</legend>
        <ResourcePanel resource={sports} label={t("sports")}>{items => <div className="community-checks">{items.map(sport => <label key={sport.slug}>
          <input type="checkbox" checked={profile.sports.includes(sport.slug)} onChange={e => patch({ sports: toggle(profile.sports, sport.slug, e.target.checked) })} />{sport.name}
        </label>)}</div>}</ResourcePanel>
      </fieldset>
      <PreferenceFields value={profile} change={patch} />
      <fieldset className="community-options"><legend>{t("Privacy")}</legend>
        <label><input type="checkbox" checked={profile.is_public} onChange={e => patch({ is_public: e.target.checked })} /> {t("Publish in the player directory")}</label>
        <label><input type="checkbox" checked={profile.show_details} onChange={e => patch({ show_details: e.target.checked })} /> {t("Share my bio, city and playing preferences on my public profile")}</label>
        <p className="field-hint">{t("Your email stays private. Published profiles with hidden details can be found by display name only.")}</p>
      </fieldset>
    </fieldset>
    <MutationFeedback {...mutation} />
    <button type="submit" className="button button-primary" disabled={mutation.busy}>{t("Save player profile")}</button>
  </form>
}

function OwnProfile() {
  const resource = useResource<Profile>('/community/players/me/')
  return <CommunityShell>
    <div className="booking-heading"><span className="eyebrow">{t("OYNA / COMMUNITY")}</span><h1>{t("My player profile")}</h1>
      <p className="muted">{t("Choose how you appear to other players and which preferences captains can use.")}</p></div>
    <ResourcePanel resource={resource} label={t("your profile")}>{profile => <ProfileForm initial={profile} />}</ResourcePanel>
  </CommunityShell>
}

export function ProfileEditorPage() {
  return <PlayerAccess><OwnProfile /></PlayerAccess>
}

function TeamForm({ initial }: { initial?: Team }) {
  const [team, setTeam] = useState<Omit<Team, 'id' | 'is_sample' | 'member_count'>>(initial ?? blankTeam)
  const patch = (value: Partial<Team>) => setTeam(previous => ({ ...previous, ...value }))
  const { cities, sports } = useTaxonomy()
  const mutation = useMutation()
  const navigate = useNavigate()
  return <form className="surface community-form" onSubmit={async event => {
    event.preventDefault()
    const { name, description, city, sport, level, positions, availability, recruiting } = team
    const response = await mutation.submit<Team>(initial ? `/community/teams/${initial.id}/edit/` : '/community/teams/create/',
      { name, description, city, sport, level, positions, availability, recruiting }, { method: initial ? 'PUT' : 'POST' })
    if (response) navigate(`/community/teams/${response.data.id}`, { state: { teamSaved: true } })
  }}>
    <fieldset disabled={mutation.busy} className="community-form-fields">
      <h2>{t("Team information")}</h2>
      <Field label={t("Team name")}>{id => <input id={id} value={team.name} required maxLength={80} onChange={e => patch({ name: e.target.value })} />}</Field>
      <Field label={t("Description")}>{id => <textarea id={id} value={team.description} rows={3} maxLength={500} onChange={e => patch({ description: e.target.value })} />}</Field>
      <div className="community-pair">
        <Field label={t("City")}>{id => <select id={id} required value={team.city} onChange={e => patch({ city: e.target.value })}>
          <option value="">{t("Choose a city")}</option>
          {cities.result.status === 'ready' && cities.result.data.map(city => <option key={city.slug} value={city.slug}>{t(city.name)}</option>)}
        </select>}</Field>
        <Field label={t("Sport")}>{id => <select id={id} required value={team.sport} onChange={e => patch({ sport: e.target.value })}>
          <option value="">{t("Choose a sport")}</option>
          {sports.result.status === 'ready' && sports.result.data.map(sport => <option key={sport.slug} value={sport.slug}>{t(sport.name)}</option>)}
        </select>}</Field>
      </div>
      {(cities.result.status === 'error' || sports.result.status === 'error') && <button type="button" className="text-link" onClick={() => { cities.retry(); sports.retry() }}>{t("Retry city and sport lists")}</button>}
      <h2>{t("Recruitment preferences")}</h2>
      <PreferenceFields value={team} change={patch} />
      <div className="community-checks"><label><input type="checkbox" checked={team.recruiting} onChange={e => patch({ recruiting: e.target.checked })} /> {t("Accept applications")}</label></div>
    </fieldset>
    <MutationFeedback {...mutation} />
    <button type="submit" className="button button-primary" disabled={mutation.busy}>{initial ? t("Save team") : t("Create team")}</button>
  </form>
}

function TeamEditContent({ id }: { id: string }) {
  const team = useResource<TeamDetail>(`/community/teams/${id}/`)
  return <ResourcePanel resource={team} label={t("team")}>{data => data.my_role === 'CAPTAIN' ? <TeamForm initial={data} /> :
    <p className="message message-error" role="alert">{t("Only this team's captain can edit it.")}</p>}</ResourcePanel>
}

export function TeamEditorPage() {
  const { id } = useParams()
  return <PlayerAccess><CommunityShell>
    <div className="booking-heading"><Link to={id ? `/community/teams/${id}` : '/community/teams'} className="text-link back-link">{t("Back to")} {id ? t("team") : t("teams")}</Link>
      <h1>{id ? t("Edit your team") : t("Create a team")}</h1></div>
    {id ? <TeamEditContent key={id} id={id} /> : <TeamForm />}
  </CommunityShell></PlayerAccess>
}
