import { t, tf } from '../../shared/i18n'
import { useRef, useState } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { displayDay, almatyDate } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { PlayerAccess } from '../bookings/History'
import { Avatar, CommunityShell, MutationFeedback, PreferenceSummary } from './CommunityUI'
import { DirectoryFilters, DirectoryPagination, queryKeys } from './Discovery'
import { human, taxonomy } from './types'
import type { Membership, Page, Profile, Recommendation, TeamDetail, TeamRequest } from './types'

export function PlayerProfilePage() {
  const { id } = useParams()
  const resource = useResource<Profile>(`/community/players/${id}/`)
  return <CommunityShell>
    <Link to="/community/players" className="text-link back-link">{t("Back to players")}</Link>
    <ResourcePanel resource={resource} label={t("player profile")}>{player => <>
      <header className="surface community-profile-head">
        <Avatar player={player} large />
        <div><span className="eyebrow">{t("PLAYER PROFILE")}</span><h1>{player.display_name}</h1>
          <p className="muted">{player.city ? taxonomy(player.city) : ''}</p>
          {player.is_sample && <span className="pill pill-pending">{t("Demo profile")}</span>}</div>
      </header>
      <div className="community-columns">
        <section className="surface community-section"><h2>{t("Playing preferences")}</h2>
          {player.show_details ? <PreferenceSummary preferences={player} /> : <p className="muted">{t("This player keeps their playing preferences private.")}</p>}
        </section>
        <section className="surface community-section"><h2>{t("About")}</h2>
          <p className="community-copy">{player.about || t("No public bio.")}</p>
          {player.sports.length > 0 && <ul className="community-tags">{player.sports.map(sport => <li className="pill" key={sport}>{taxonomy(sport)}</li>)}</ul>}
        </section>
      </div>
    </>}</ResourcePanel>
  </CommunityShell>
}

function Recommendations({ id }: { id: string }) {
  const [params, setParams] = useSearchParams()
  const resource = useResource<Page<Recommendation>>(`/community/teams/${id}/recommendations/?${params}`)
  const mutation = useMutation()
  const [sent, setSent] = useState<string[]>([])
  return <section className="community-section surface">
    <div><h2>{t("Player recommendations")}</h2><p className="muted">{t("Compatibility points use the preferences shared by your team and each player.")}</p></div>
    <DirectoryFilters key={queryKeys.map(key => params.get(key)).join('|')} params={params} submit={setParams} />
    <MutationFeedback {...mutation} />
    <ResourcePanel resource={resource} label={t("recommendations")}>{result => result.results.length ? <>
      <div className="recommendation-grid">{result.results.map(item => <article className="recommendation-card" key={item.player.id}>
        <div className="community-card-identity">
          <Avatar player={item.player} /><Link className="text-link" to={`/community/players/${item.player.id}`}>{item.player.display_name}</Link>
          <strong className="compatibility-score">{item.score}<small> / 100</small></strong>
        </div>
        <dl className="score-breakdown">{Object.entries(item.weights).map(([key, weight]) => <div key={key}>
          <dt>{human(key)}</dt><dd><progress aria-label={tf("{0} compatibility", human(key))} max={weight} value={item.breakdown[key]} />{item.breakdown[key]} / {weight}</dd>
        </div>)}</dl>
        <details className="score-reasons">
          <summary>{t("How this score was calculated")}</summary>
          <dl>{Object.entries(item.reasons).map(([category, reason]) => <div key={category}><dt>{human(category)}</dt><dd>{reason}</dd></div>)}</dl>
        </details>
        <button className="button button-outline" disabled={mutation.busy || sent.includes(item.player.id)} onClick={async () => {
          const response = await mutation.submit(`/community/teams/${id}/invite/`, { player_id: item.player.id }, { notice: 'Invitation sent.' })
          if (response) setSent(previous => [...previous, item.player.id])
        }}>{sent.includes(item.player.id) ? t("Invited") : t("Invite to team")}</button>
      </article>)}</div>
      <DirectoryPagination result={result} params={params} />
    </> : <Feedback title={t("No eligible players")}><p>{t("Try different filters or check back once more players publish a profile.")}</p></Feedback>}</ResourcePanel>
  </section>
}

function TeamOverview({ team }: { team: TeamDetail }) {
  const { session } = useSession()
  const { state } = useLocation()
  const mutation = useMutation()
  const [role, setRole] = useState(team.my_role)
  const [applied, setApplied] = useState(team.my_pending_request === 'APPLICATION')
  const [members, setMembers] = useState(team.members)
  const dialog = useRef<HTMLDialogElement>(null)
  const captain = role === 'CAPTAIN'
  const player = session.status === 'authenticated' && session.user.role === 'PLAYER' ? session.user : null
  return <>
    <header className="surface community-profile-head">
      <span className="team-crest avatar-large" aria-hidden="true">{team.name.split(/\s+/).slice(0, 2).map(part => [...part][0]).join('').toUpperCase()}</span>
      <div><span className="eyebrow">{t("TEAM PROFILE")}</span><h1>{team.name}</h1>
        <p className="muted">{taxonomy(team.city)} · {taxonomy(team.sport)} · {members.length} {members.length === 1 ? t("member") : t("members")}</p>
        <div className="community-tags"><span className="pill">{team.recruiting ? t("Recruiting") : t("Applications closed")}</span>
          {team.is_sample && <span className="pill pill-pending">{t("Demo team")}</span>}</div>
      </div>
    </header>
    {state?.teamSaved === true && <p className="message" role="status">{t("Team saved.")}</p>}
    <MutationFeedback {...mutation} />
    <div className="community-columns">
      <section className="surface community-section"><h2>{t("Recruitment")}</h2>
        {team.description && <p className="community-copy">{team.description}</p>}
        <PreferenceSummary preferences={team} />
        <div className="action-row">
          {captain && <Link className="button button-primary" to={`/community/teams/${team.id}/edit`}>{t("Edit team")}</Link>}
          {role === 'MEMBER' && <button className="button button-outline" onClick={() => dialog.current?.showModal()}>{t("Leave team")}</button>}
          {!role && player && (applied || team.my_pending_request === 'INVITATION') && <Link className="button button-outline" to="/community/requests">{applied ? t("View my application") : t("View invitation")}</Link>}
          {!role && player && !applied && !team.my_pending_request && team.recruiting && <button className="button button-primary" disabled={mutation.busy} onClick={async () => {
            if (await mutation.submit(`/community/teams/${team.id}/apply/`, {}, { notice: 'Application sent.' })) setApplied(true)
          }}>{t("Apply to join")}</button>}
          {session.status === 'anonymous' && team.recruiting && <Link className="button button-primary" to="/login" state={{ returnTo: `/community/teams/${team.id}` }}>{t("Sign in to apply")}</Link>}
        </div>
      </section>
      <section className="surface community-section"><h2>{t("Roster")}</h2>
        <ul className="community-roster">{members.map((member, index) => <li key={member.id ?? index}>
          <Avatar player={member} />
          {member.id ? <Link className="text-link" to={`/community/players/${member.id}`}>{member.display_name}</Link> : <span>{member.display_name}</span>}
          <span className="pill">{human(member.role)}</span>
        </li>)}</ul>
      </section>
    </div>
    {captain && <Recommendations id={team.id} />}
    <dialog className="booking-dialog" ref={dialog} aria-labelledby="leave-team-title">
      <h2 id="leave-team-title">{t("Leave")} {team.name}?</h2><p className="muted">{t("Your membership will move to your history.")}</p>
      <div className="action-row dialog-actions">
        <button className="button button-outline" autoFocus onClick={() => dialog.current?.close()} disabled={mutation.busy}>{t("Stay on team")}</button>
        <button className="button button-danger" disabled={mutation.busy} onClick={async () => {
          const response = await mutation.submit(`/community/teams/${team.id}/leave/`, {}, { notice: 'You left the team.' })
          dialog.current?.close()
          if (response) {
            setRole(null)
            setMembers(previous => previous.filter(member => !member.mine))
          }
        }}>{t("Confirm leave")}</button>
      </div>
    </dialog>
  </>
}

export function TeamDetailsPage() {
  const { id } = useParams()
  const { session } = useSession()
  const actor = session.status === 'authenticated' ? session.user.id : ''
  const key = id + actor
  return <TeamDetails key={key} path={session.status === 'loading' ? null : `/community/teams/${id}/`} />
}

function TeamDetails({ path }: { path: string | null }) {
  const resource = useResource<TeamDetail>(path)
  return <CommunityShell>
    <Link className="text-link back-link" to="/community/teams">{t("Back to teams")}</Link>
    <ResourcePanel resource={resource} label={t("team")}>{team => <TeamOverview team={team} />}</ResourcePanel>
  </CommunityShell>
}

function RequestRows({ initial }: { initial: TeamRequest[] }) {
  const [rows, setRows] = useState(initial)
  const mutation = useMutation()
  return <>
    <MutationFeedback {...mutation} />
    <div className="community-row-list">
      {rows.map(row => <article className="surface community-row" key={row.id}>
        <div><span className="eyebrow">{human(row.kind)} · {row.outgoing ? t("Sent") : t("Received")}</span>
          <h3><Link className="text-link" to={`/community/teams/${row.team_id}`}>{row.team_name}</Link></h3><p className="muted">{row.player.display_name}</p></div>
        <span className={`pill ${row.status === 'PENDING' ? 'pill-pending' : ''}`}>{human(row.status)}</span>
        {row.status === 'PENDING' && <div className="action-row">{(row.outgoing ? ['withdraw'] : ['accept', 'reject']).map(action =>
          <button className={`button ${action === 'accept' ? 'button-primary' : 'button-outline'}`} key={action} disabled={mutation.busy} onClick={async () => {
            const response = await mutation.submit<TeamRequest>(`/community/requests/${row.id}/decision/`, { action }, { notice: 'Request updated.' })
            if (response) setRows(previous => previous.map(item => item.id === row.id ? response.data : item))
          }}>{human(action)}</button>)}</div>}
      </article>)}
    </div>
  </>
}

function Requests() {
  const [params] = useSearchParams()
  const showingMemberships = params.get('view') === 'memberships'
  const page = params.get('page') ?? '1'
  const requests = useResource<Page<TeamRequest>>(showingMemberships ? null : `/community/requests/?page=${encodeURIComponent(page)}`)
  const memberships = useResource<Page<Membership>>(showingMemberships ? `/community/memberships/?page=${encodeURIComponent(page)}` : null)
  return <CommunityShell>
    <div className="booking-heading"><span className="eyebrow">{t("OYNA / COMMUNITY")}</span><h1>{t("Invitations & applications")}</h1></div>
    <nav className="booking-tabs" aria-label={t("Team activity")}><Link to="/community/requests" aria-current={!showingMemberships ? 'page' : undefined}>{t("Requests")}</Link>
      <Link to="?view=memberships" aria-current={showingMemberships ? 'page' : undefined}>{t("Membership history")}</Link></nav>
    {showingMemberships ? <ResourcePanel resource={memberships} label={t("membership history")}>{result => result.results.length ? <>
      <div className="community-row-list">{result.results.map(row => <article className="surface community-row" key={row.team_id + row.joined_at}>
        <div><h3><Link className="text-link" to={`/community/teams/${row.team_id}`}>{row.team_name}</Link></h3>
          <p className="muted">{human(row.role)} {t("· Joined")} {displayDay(almatyDate(new Date(row.joined_at)))}</p></div>
        <span className="pill">{row.left_at ? tf("Left {0}", displayDay(almatyDate(new Date(row.left_at)))) : t("Active member")}</span>
      </article>)}</div><DirectoryPagination result={result} params={params} />
    </> : <Feedback title={t("No team membership history")} />}</ResourcePanel> :
      <ResourcePanel resource={requests} label={t("invitations and applications")}>{result => result.results.length ? <>
        <RequestRows key={page} initial={result.results} /><DirectoryPagination result={result} params={params} />
      </> : <Feedback title={t("No invitations or applications")}><Link className="button button-primary" to="/community/teams">{t("Browse teams")}</Link></Feedback>}</ResourcePanel>}
  </CommunityShell>
}

export function TeamRequestsPage() {
  return <PlayerAccess><Requests /></PlayerAccess>
}
