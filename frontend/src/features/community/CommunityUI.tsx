import { t } from '../../shared/i18n'
import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { RequestError } from '../../shared/Form'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import type { Lookup } from '../facilities/types'
import { days, human, periods, taxonomy } from './types'
import type { Preferences, Profile, PlayerStub, Team } from './types'

export function useTaxonomy() {
  return { cities: useResource<Lookup[]>('/cities/'), sports: useResource<Lookup[]>('/sports/') }
}

export function CommunityNav() {
  const { session } = useSession()
  const player = session.status === 'authenticated' && session.user.role === 'PLAYER'
  return <nav className="booking-tabs community-tabs" aria-label={t("Community navigation")}>
    <NavLink to="/community/players">{t("Players")}</NavLink>
    <NavLink to="/community/teams">{t("Teams")}</NavLink>
    {player && <>
      <NavLink to="/community/requests">{t("Invitations & applications")}</NavLink>
      <NavLink to="/community/profile">{t("My player profile")}</NavLink>
    </>}
  </nav>
}

export function CommunityShell({ children }: { children: ReactNode }) {
  return <section className="booking-shell community-shell"><CommunityNav />{children}</section>
}

export function CommunityHeading({ label, title, children }: { label: string; title: string; children?: ReactNode }) {
  return <header className="community-hero">
    <div><span className="eyebrow">{t(label)}</span><h1>{title}</h1>{children}</div>
    <div className="community-pitch" aria-hidden="true"><span /><i /><b /></div>
  </header>
}

export function Avatar({ player, large = false }: { player: PlayerStub; large?: boolean }) {
  const initials = player.display_name.trim().split(/\s+/).slice(0, 2).map(part => [...part][0]).join('').toUpperCase()
  return <span className={`community-avatar avatar-${player.avatar} ${large ? 'avatar-large' : ''}`} aria-hidden="true">{initials}</span>
}

export function PlayerCard({ player }: { player: Profile }) {
  return <article className="surface community-card">
    <div className="community-card-identity">
      <Avatar player={player} />
      <div><h2>{player.display_name}</h2><p className="muted">{[player.city && taxonomy(player.city), player.level && human(player.level)].filter(Boolean).join(' · ') || t("Player")}</p></div>
    </div>
    <div className="community-tags">
      {player.is_sample && <span className="pill pill-pending">{t("Demo profile")}</span>}
      {player.sports.map(sport => <span className="pill" key={sport}>{taxonomy(sport)}</span>)}
    </div>
    {player.about && <p className="community-clamp">{player.about}</p>}
    <Link className="button button-outline" to={`/community/players/${player.id}`}>{t("View profile")}<span className="sr-only"> {t("for")} {player.display_name}</span></Link>
  </article>
}

export function TeamCard({ team }: { team: Team }) {
  return <article className="surface community-card">
    <div className="community-card-identity">
      <span className="team-crest" aria-hidden="true">{team.name.split(/\s+/).slice(0, 2).map(part => [...part][0]).join('').toUpperCase()}</span>
      <div><h2>{team.name}</h2><p className="muted">{taxonomy(team.city)} · {taxonomy(team.sport)}</p></div>
    </div>
    <div className="community-tags">
      <span className={`pill ${team.recruiting ? '' : 'pill-pending'}`}>{team.recruiting ? t("Recruiting") : t("Applications closed")}</span>
      {team.is_sample && <span className="pill pill-pending">{t("Demo team")}</span>}
    </div>
    {team.description && <p className="community-clamp">{team.description}</p>}
    <p className="muted">{team.member_count} {team.member_count === 1 ? t("member") : t("members")}{team.level ? ` · ${human(team.level)}` : ''}</p>
    <Link className="button button-outline" to={`/community/teams/${team.id}`}>{t("View team")}<span className="sr-only"> {team.name}</span></Link>
  </article>
}

export function PreferenceSummary({ preferences }: { preferences: Preferences }) {
  return <dl className="community-facts">
    <div><dt>{t("Playing level")}</dt><dd>{preferences.level ? human(preferences.level) : t("Unspecified")}</dd></div>
    <div><dt>{t("Positions")}</dt><dd>{preferences.positions.map(human).join(', ') || t("Unspecified")}</dd></div>
    <div><dt>{t("Weekly availability")}</dt><dd>{preferences.availability.length ? <ul className="community-tags">
      {days.map((day, index) => {
        const selected = periods.filter(period => preferences.availability.includes(`${index}-${period}`))
        return selected.length ? <li className="pill" key={day}>{day.slice(0, 3)} · {selected.map(human).join(', ')}</li> : null
      })}
    </ul> : t("Unspecified")}</dd></div>
  </dl>
}

export function MutationFeedback({ error, notice }: { error: Parameters<typeof RequestError>[0]['error']; notice: string }) {
  return <><RequestError error={error} />{notice && <p className="message" role="status">{t(notice)}</p>}</>
}
