import { t, tf } from '../../shared/i18n'
import { useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { almatyDate, displayDay, localTime, money } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { Field } from '../../shared/Form'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { useSession } from '../accounts/Session'
import { BookingStatus, BookingTime } from '../bookings/BookingUI'
import { PlayerAccess } from '../bookings/History'
import type { Booking } from '../bookings/types'
import { Avatar, MutationFeedback } from '../community/CommunityUI'
import { DirectoryPagination } from '../community/Discovery'
import { human } from '../community/types'
import type { Page, PlayerStub, Profile } from '../community/types'

type PaymentStatus = 'OUTSTANDING' | 'PENDING' | 'PAID' | 'FAILED' | 'REFUNDED' | 'VOID'
type InvitationStatus = 'INVITED' | 'ACCEPTED' | 'DECLINED' | 'CANCELLED'
type Share = {
  id: string; mine: boolean; player: PlayerStub; amount_kzt: number; status: PaymentStatus
  invitation_status: InvitationStatus; invitation_decided_at: string | null; attempt: number | null
}
type Split = {
  id: string; venue: string; starts_at: string; booking_id: string | null; organizer: boolean
  total_price_kzt: number | null; mode: 'EQUAL' | 'CUSTOM'; open: boolean; cancelled: boolean
  amounts: Record<PaymentStatus, number>; shares: Share[]; mock_enabled: boolean
  events?: { kind: 'SUCCESS' | 'FAILURE' | 'VOID' | 'REFUND'; attempt: number; happened_at: string }[]
}
const amountLabels: Record<PaymentStatus, string> = {
  OUTSTANDING: 'Outstanding', PENDING: 'Pending', PAID: 'Paid', FAILED: 'Failed', REFUNDED: 'Refunded', VOID: 'Closed',
}
const noticeText = 'No real money will be charged. These mock payments track participant shares of a private reservation.'

function DirectoryPicker({ selected, add, own }: { selected: Profile[]; add: (value: Profile) => void; own: string }) {
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const resource = useResource<Page<Profile>>(`/community/players/?q=${encodeURIComponent(query)}&page=${page}&page_size=8`)
  return <section className="community-section surface">
    <div><h2>{t("Invite players")}</h2><p className="muted">{t("Choose players with published Community profiles.")}</p></div>
    <form className="picker-search" onSubmit={event => { event.preventDefault(); setQuery(search.trim()); setPage(1) }}>
      <Field label={t("Search player names")}>{id => <input id={id} maxLength={80} value={search} onChange={e => setSearch(e.target.value)} />}</Field>
      <button className="button button-outline" type="submit">{t("Search")}</button>
    </form>
    <ResourcePanel resource={resource} label={t("players")}>{result => <>
      <ul className="community-roster">
        {result.results.filter(player => player.id !== own).map(player => <li key={player.id}><Avatar player={player} />
          <span>{player.display_name} {player.is_sample && <span className="pill pill-pending">{t("Demo")}</span>}</span>
          <button className="button button-outline" disabled={selected.length >= 29 || selected.some(item => item.id === player.id)} onClick={() => add(player)}>
            {selected.some(item => item.id === player.id) ? t("Selected") : t("Add")}<span className="sr-only"> {player.display_name}</span>
          </button>
        </li>)}
      </ul>
      {!result.results.some(player => player.id !== own) && <p className="muted">{t("No other players on this page. Try a different name.")}</p>}
      {(result.previous || result.next) && <div className="action-row">
        {result.previous && <button className="button button-outline" onClick={() => setPage(page - 1)}>{t("Previous players")}</button>}
        {result.next && <button className="button button-outline" onClick={() => setPage(page + 1)}>{t("Next players")}</button>}
      </div>}
    </>}</ResourcePanel>
  </section>
}

function ConfigureSplit({ booking, actor }: { booking: Booking; actor: PlayerStub & { id: string } }) {
  const [selected, setSelected] = useState<Profile[]>([])
  const [custom, setCustom] = useState(false)
  const [shares, setShares] = useState<Record<string, string>>({})
  const mutation = useMutation()
  const dialog = useRef<HTMLDialogElement>(null)
  const navigate = useNavigate()
  const players = [actor, ...[...selected].sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0)]
  const total = booking.total_price_kzt
  const perPerson = Math.floor(total / players.length)
  const remainder = total % players.length
  const entered = players.reduce((sum, player) => sum + Number(shares[player.id] ?? 0), 0)
  const valid = selected.length > 0 && (custom
    ? entered === total && players.every(player => /^\d+$/.test(shares[player.id] ?? '') && Number(shares[player.id]) > 0)
    : perPerson > 0)

  async function save() {
    const response = await mutation.submit<{ id: string }>(`/bookings/${booking.id}/split/`, {
      mode: custom ? 'CUSTOM' : 'EQUAL', invitees: selected.map(player => player.id),
      shares: custom ? players.map(player => ({ player_id: player.id, amount_kzt: Number(shares[player.id]) })) : [],
    }, { idempotent: true })
    if (response) {
      dialog.current?.close()
      navigate(`/splits/${response.data.id}`, { state: { sent: true }, replace: true })
    }
  }

  return <div className="community-columns split-configure">
    <DirectoryPicker selected={selected} add={profile => setSelected(previous => [...previous, profile])} own={actor.id} />
    <form className="surface community-section" onSubmit={event => { event.preventDefault(); if (valid) dialog.current?.showModal() }}>
      <div><h2>{t("Share allocation")}</h2><p className="muted">{players.length} {players.length === 1 ? t("person") : t("people")} {t("including you")}</p></div>
      <fieldset className="community-options"><legend>{t("Split method")}</legend><div className="community-checks">
        <label><input name="split-mode" type="radio" checked={!custom} onChange={() => setCustom(false)} /> {t("Equal shares")}</label>
        <label><input name="split-mode" type="radio" checked={custom} onChange={() => setCustom(true)} /> {t("Custom amounts")}</label>
      </div></fieldset>
      <div className="split-share-list">
        {players.map((player, index) => <div className="split-config-row" key={player.id}>
          <div><strong>{player.display_name}</strong><p className="muted">{index === 0 ? t("Organizer · you") : t("Invitee")}</p></div>
          {custom ? <Field label={tf("{0} share (KZT)", player.display_name)}>{id => <input id={id} required type="number" min={1} max={total} step={1}
            value={shares[player.id] ?? ''} onChange={event => setShares(previous => ({ ...previous, [player.id]: event.target.value }))} />}</Field>
            : <strong>{money(perPerson + Number(index < remainder))}</strong>}
          {index > 0 && <button type="button" className="text-link" onClick={() => setSelected(previous => previous.filter(item => item.id !== player.id))}>{t("Remove")}<span className="sr-only"> {player.display_name}</span></button>}
        </div>)}
      </div>
      <div className="checkout-total"><span>{t("Agreed booking total")}</span><strong>{money(total)}</strong></div>
      {custom && <p className="muted">{t("Allocated")} {money(entered)} {t("of")} {money(total)}</p>}
      <button type="submit" className="button button-primary" disabled={!valid || mutation.busy}>{t("Review and send invitations")}</button>
    </form>
    <dialog className="booking-dialog" ref={dialog} aria-labelledby="split-send-title" onCancel={event => { if (mutation.busy) event.preventDefault() }}>
      <h2 id="split-send-title">{t("Send split invitations?")}</h2>
      <p className="muted">{t("Share amounts are final once sent. Your reservation remains confirmed while participants pay their shares.")}</p>
      <MutationFeedback {...mutation} />
      <div className="action-row dialog-actions">
        <button type="button" className="button button-outline" autoFocus disabled={mutation.busy} onClick={() => dialog.current?.close()}>{t("Review allocation")}</button>
        <button type="button" className="button button-primary" disabled={mutation.busy} onClick={save}>{mutation.busy ? t("Sending…") : t("Send invitations")}</button>
      </div>
    </dialog>
  </div>
}

function NewSplit({ id }: { id: string }) {
  const { session } = useSession()
  const booking = useResource<Booking>(`/bookings/${id}/`)
  const existing = useResource<{ group: Split | null }>(booking.result.status === 'ready' && booking.result.data.type === 'PRIVATE' ? `/bookings/${id}/split/` : null)
  if (session.status !== 'authenticated') return null
  const actor = { ...session.user, avatar: '', is_sample: false }
  return <section className="booking-shell community-shell">
    <Link to={`/bookings/${id}`} className="text-link back-link">{t("Back to reservation")}</Link>
    <ResourcePanel resource={booking} label={t("reservation")}>{data => <>
      <div className="booking-heading"><span className="eyebrow">{t("OYNA / PRIVATE RESERVATION")}</span><h1>{t("Split this booking")}</h1>
        <p className="muted">{data.facility.name} · <BookingTime slot={data} year /></p></div>
      <p className="message">{t(noticeText)}</p>
      {data.type !== 'PRIVATE' ? <Feedback title={t("Private reservation required")} /> :
        <ResourcePanel resource={existing} label={t("split")}>{result => result.group ?
          <Feedback title={t("This booking already has a split")}><Link className="button button-primary" to={`/splits/${result.group.id}`}>{t("View payment progress")}</Link></Feedback> :
          data.status === 'CONFIRMED' && Date.parse(data.starts_at) > Date.now() ? <ConfigureSplit booking={data} actor={actor} /> :
            <Feedback title={t("This reservation is closed")}><BookingStatus booking={data} /></Feedback>}</ResourcePanel>}
    </>}</ResourcePanel>
  </section>
}

export function ConfigureSplitPage() {
  const { id } = useParams()
  return <PlayerAccess>{id && <NewSplit id={id} />}</PlayerAccess>
}

function SplitDate({ startsAt }: { startsAt: string }) {
  return <>{displayDay(almatyDate(new Date(startsAt)))} · {localTime(startsAt)} {t("Almaty time")}</>
}

function SplitList() {
  const [params] = useSearchParams()
  const page = params.get('page') ?? '1'
  const splits = useResource<Page<Split>>(`/splits/?page=${encodeURIComponent(page)}`)
  return <section className="booking-shell community-shell">
    <Link className="text-link back-link" to="/bookings">{t("Back to my bookings")}</Link>
    <div className="booking-heading"><span className="eyebrow">{t("OYNA / PLAYER")}</span><h1>{t("My booking splits")}</h1>
      <p className="muted">{t("Track invitations, participant shares and mock refunds.")}</p></div>
    <ResourcePanel resource={splits} label={t("booking splits")}>{result => result.results.length ? <>
      <div className="community-row-list">{result.results.map(group => <article key={group.id} className="surface community-row">
        <div><span className="eyebrow">{group.organizer ? t("Organizer") : t("Participant")}{group.cancelled ? ` · ${t("Booking cancelled")}` : ''}</span>
          <h2>{group.venue}</h2><p className="muted"><SplitDate startsAt={group.starts_at} /></p></div>
        <span className="pill">{group.organizer ? tf("{0} shares", group.shares.length) : group.shares[0] ? human(group.shares[0].invitation_status) : ''}</span>
        <Link className="button button-outline" to={`/splits/${group.id}`}>{t("View split")}</Link>
      </article>)}</div><DirectoryPagination result={result} params={params} />
    </> : <Feedback title={t("No booking splits yet")}><p>{t("Open an upcoming private reservation to invite players.")}</p>
      <Link className="button button-primary" to="/bookings">{t("My bookings")}</Link></Feedback>}</ResourcePanel>
  </section>
}

export function SplitsPage() {
  return <PlayerAccess><SplitList /></PlayerAccess>
}

function SplitDetails({ group, update }: { group: Split; update: (group: Split) => void }) {
  const mutation = useMutation()
  const own = group.shares.find(share => share.mine)
  async function act(action: string, invitation = false) {
    if (!own) return
    const response = await mutation.submit<{ group: Split }>(`/splits/shares/${own.id}/${invitation ? 'decision' : 'simulate'}/`,
      invitation ? { action } : { action, attempt: own.attempt }, {
        idempotent: true,
        notice: ({ accept: 'Invitation accepted.', decline: 'Invitation declined.', start: 'Mock payment is pending.',
          success: 'Mock payment recorded.', failure: 'Mock payment failed. You can start a new attempt.' })[action],
      })
    if (response) update(response.data.group)
  }

  return <div className="community-columns split-details">
    <section className="surface community-section">
      <div><span className="eyebrow">{t("PRIVATE RESERVATION")}</span><h2>{group.venue}</h2><p className="muted"><SplitDate startsAt={group.starts_at} /></p></div>
      {group.cancelled && <p className="message">{t("Booking cancelled. Paid mock shares were refunded.")}</p>}
      <h3>{group.organizer ? t("Payment progress") : t("Your share")}</h3>
      <dl className="split-amounts">
        {Object.entries(group.amounts).map(([status, amount]) => <div key={status}><dt>{t(amountLabels[status as PaymentStatus])}</dt><dd>{money(amount)}</dd></div>)}
      </dl>
      {group.total_price_kzt !== null && <div className="checkout-total"><span>{t("Agreed booking total")}</span><strong>{money(group.total_price_kzt)}</strong></div>}
      <div className="split-share-list">
        {group.shares.map(share => <div className="split-config-row" key={share.id}>
          <div><strong>{share.mine ? t("You") : share.player.display_name}</strong><p className="muted">{human(share.invitation_status)}</p></div>
          <strong>{money(share.amount_kzt)}</strong><span className={`pill ${share.status === 'FAILED' || share.status === 'PENDING' ? 'pill-pending' : ''}`}>{t(amountLabels[share.status])}</span>
        </div>)}
      </div>
      {group.booking_id && <Link className="button button-outline" to={`/bookings/${group.booking_id}`}>{t("View reservation")}</Link>}
    </section>
    <section className="surface community-section">
      <div><span className="pill">{t("SIMULATION")}</span><h2>{t("Your mock payment")}</h2><p className="muted">{t(noticeText)}</p></div>
      <MutationFeedback {...mutation} />
      {own && <><div className="checkout-total"><span>{t("Your share")}</span><strong>{money(own.amount_kzt)}</strong></div>
        {group.open && own.invitation_status === 'INVITED' && <div className="action-row">
          <button className="button button-primary" disabled={mutation.busy} onClick={() => act('accept', true)}>{t("Accept invitation")}</button>
          <button className="button button-outline" disabled={mutation.busy} onClick={() => act('decline', true)}>{t("Decline")}</button>
        </div>}
        {group.open && own.invitation_status === 'ACCEPTED' && group.mock_enabled && <>
          {(own.status === 'OUTSTANDING' || own.status === 'FAILED') && <button className="button button-primary" disabled={mutation.busy} onClick={() => act('start')}>
            {own.status === 'FAILED' ? t("Start another attempt") : t("Start mock payment")}</button>}
          {own.status === 'PENDING' && <div className="action-row">
            <button className="button button-primary" disabled={mutation.busy} onClick={() => act('success')}>{t("Simulate success")}</button>
            <button className="button button-outline" disabled={mutation.busy} onClick={() => act('failure')}>{t("Simulate failure")}</button>
          </div>}
        </>}
        {!group.open && <p className="muted">{t("This split is closed to further payments.")}</p>}
        {!group.mock_enabled && <p className="muted">{t("Mock payments are disabled in this environment.")}</p>}
      </>}
      {Boolean(group.events?.length) && <><h3>{t("Payment history")}</h3><ul className="split-share-list">{group.events?.map((event, index) =>
        <li key={index} className="split-config-row"><strong>{human(event.kind)}</strong><span className="muted">{t("Attempt")} {event.attempt} · <SplitDate startsAt={event.happened_at} /></span></li>)}</ul></>}
    </section>
  </div>
}

function Detail({ id }: { id: string }) {
  const data = useResource<Split>(`/splits/${id}/`)
  const [local, setLocal] = useState<Split>()
  const { state } = useLocation()
  return <section className="booking-shell community-shell">
    <Link className="text-link back-link" to="/splits">{t("Back to my booking splits")}</Link>
    <div className="booking-heading"><span className="eyebrow">{t("OYNA / PRIVATE RESERVATION")}</span><h1>{t("Booking split")}</h1></div>
    <div className="action-row"><button className="button button-outline" onClick={() => { setLocal(undefined); data.retry() }}>{t("Refresh payment progress")}</button></div>
    {state?.sent && <p className="message" role="status">{t("Split invitations sent.")}</p>}
    <ResourcePanel resource={data} label={t("booking split")}>{group => <SplitDetails group={local ?? group} update={setLocal} />}</ResourcePanel>
  </section>
}
export function SplitDetailPage() {
  const { id } = useParams()
  return <PlayerAccess>{id && <Detail key={id} id={id} />}</PlayerAccess>
}
