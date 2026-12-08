import { useSearchParams } from 'react-router-dom'
import { almatyToday, displayDay, money, shiftDay } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { Field } from '../../shared/Form'
import { locale, t } from '../../shared/i18n'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useResource } from '../../shared/useResource'
import { BusinessLayout } from '../business/Business'
import type { OwnedFacility } from '../facilities/types'
import type { Page } from '../community/types'

type Occupancy = { booked_minutes: number; offered_minutes: number; occupancy_rate: number | null }
type Heat = Occupancy & { weekday: number; hour: number }
type Trend = { day: string; booking_value: number; confirmed: number; cancelled: number }
type Payment = { source: 'split' | 'match'; success_events: number; failed_events: number; refund_events: number; simulated_volume: number; simulated_refunds: number; simulated_net: number }
type Analytics = {
  period: { start: string; end: string; timezone: string }
  bookings: { total: number; confirmed: number; completed: number; cancelled: number; booking_value: number; completed_value: number; recovered_slots: number; recovered_value: number; cancellation_rate: number | null }
  matches: { published: number; confirmed: number; expired: number; open: number; confirmation_rate: number | null; expiration_rate: number | null }
  customers: { unique_customers: number; repeat_customers: number; repeat_rate: number | null }
  occupancy: Record<'total' | 'peak' | 'off_peak', Occupancy>
  owner_earnings_estimate: number; platform_revenue: number | null
  trends: Trend[]; payments: Payment[]; heatmap: Heat[]
  facilities: (Occupancy & { id: string; name: string; is_sample: boolean; confirmed: number; booking_value: number })[]
  facility_count: number
}
const number = (value: number) => new Intl.NumberFormat(locale(), { maximumFractionDigits: 2 }).format(value)
const rate = (value: number | null) => value === null ? '—' : new Intl.NumberFormat(locale(), { style: 'percent', maximumFractionDigits: 1 }).format(value / 100)
const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

function Stat({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="surface insight-kpi"><dt>{t(label)}</dt><dd><strong>{value}</strong><small>{detail}</small></dd></div>
}

function Heatmap({ cells }: { cells: Heat[] }) {
  const hours = [...new Set(cells.map(cell => cell.hour))].sort((a, b) => a - b)
  return <section className="surface ops-panel"><div className="ops-heading"><h2>{t('Weekly occupancy')}</h2>
    <p>{t('Booked minutes as a share of offered minutes in each Almaty hour.')}</p>
    <p className="occupancy-note">{t('Historical occupancy uses retained schedules and current block records. Changes to past schedules can affect these figures.')}</p></div>
    {hours.length ? <div className="table-region heat-region" tabIndex={0} role="region" aria-label={t('Weekly occupancy')}>
      <table className="heatmap-table"><thead><tr><th scope="col">{t('Day')}</th>{hours.map(hour => <th key={hour} scope="col">{String(hour).padStart(2, '0')}:00</th>)}</tr></thead>
        <tbody>{weekdays.map((day, index) => <tr key={day}>
          <th scope="row">{t(day)}</th>{hours.map(hour => {
            const cell = cells.find(entry => entry.weekday === index + 1 && entry.hour === hour)
            const percent = cell?.occupancy_rate
            return <td key={hour} className={`heat-cell heat-${percent == null ? 'empty' : percent >= 75 ? 'high' : percent >= 25 ? 'mid' : 'low'}`}
              title={cell ? `${number(cell.booked_minutes)} / ${number(cell.offered_minutes)} ${t('minutes')}` : t('No offered minutes')}>{rate(percent ?? null)}</td>
          })}
        </tr>)}</tbody>
      </table>
    </div> : <p className="ops-empty">{t('No offered minutes in this period.')}</p>}
  </section>
}

function Trends({ points, period }: { points: Trend[]; period: Analytics['period'] }) {
  const all: Trend[] = []
  for (let day = period.start; day <= period.end; day = shiftDay(day, 1)) {
    all.push(points.find(point => point.day === day) ?? { day, booking_value: 0, confirmed: 0, cancelled: 0 })
  }
  const max = Math.max(1, ...all.map(point => point.booking_value))
  return <section className="surface ops-panel">
    <div className="ops-heading"><h2>{t('Booking value trend')}</h2><p>{t('Confirmed booking value by scheduled start date.')}</p></div>
    {points.length ? <>
      <div className="trend-visual" aria-hidden="true">{all.map(point => <span key={point.day} title={`${displayDay(point.day)} · ${money(point.booking_value)}`}
        style={{ height: Math.max(1, 100 * point.booking_value / max) + '%' }} />)}</div>
      <div className="trend-axis"><span>{displayDay(period.start)}</span><span>{displayDay(period.end)}</span></div>
      <details className="ops-disclosure"><summary>{t('View trend data')}</summary><div className="table-region" tabIndex={0} role="region" aria-label={t('Booking value trend')}>
        <table><thead><tr>{['Date', 'Booking value', 'Confirmed', 'Cancelled'].map(col => <th key={col} scope="col">{t(col)}</th>)}</tr></thead>
          <tbody>{all.map(point => <tr key={point.day}><th scope="row">{displayDay(point.day)}</th><td>{money(point.booking_value)}</td><td>{number(point.confirmed)}</td><td>{number(point.cancelled)}</td></tr>)}</tbody></table>
      </div></details>
    </> : <p className="ops-empty">{t('No bookings in this period.')}</p>}
  </section>
}

function AnalyticsReport({ data }: { data: Analytics }) {
  const { bookings: b, matches: m, occupancy: o, customers: c } = data
  return <>
    <dl className="insight-grid">
      <Stat label={t("Booking value")} value={money(b.booking_value)} detail={t('Confirmed, including completed')} />
      <Stat label={t("Confirmed bookings")} value={number(b.confirmed)} detail={`${number(b.completed)} ${t('completed')}`} />
      <Stat label={t("Cancelled bookings")} value={number(b.cancelled)} detail={`${rate(b.cancellation_rate)} · ${t('Cancellation rate')}`} />
      <Stat label={t("Occupancy")} value={rate(o.total.occupancy_rate)} detail={`${number(o.total.booked_minutes)} / ${number(o.total.offered_minutes)} ${t('minutes')}`} />
      <Stat label={t("Recovered-slot value")} value={money(b.recovered_value)} detail={`${number(b.recovered_slots)} ${t('observed open-match bookings')}`} />
      <Stat label={t("Repeat customers")} value={number(c.repeat_customers)} detail={`${rate(c.repeat_rate)} · ${number(c.unique_customers)} ${t('unique customers')}`} />
    </dl>
    <div className="insight-pair">
      <Trends points={data.trends} period={data.period} />
      <section className="surface ops-panel"><div className="ops-heading"><h2>{t('Utilization and matches')}</h2><p>{t('Peak hours are 17:00–22:00 Almaty time.')}</p></div>
        <dl className="ops-stat-list">
          <div><dt>{t('Peak utilization')}</dt><dd>{rate(o.peak.occupancy_rate)}</dd></div>
          <div><dt>{t('Off-peak utilization')}</dt><dd>{rate(o.off_peak.occupancy_rate)}</dd></div>
          <div><dt>{t('Match confirmation rate')}</dt><dd>{rate(m.confirmation_rate)} · {m.confirmed}</dd></div>
          <div><dt>{t('Match expiration rate')}</dt><dd>{rate(m.expiration_rate)} · {m.expired}</dd></div>
          <div><dt>{t('Open matches')}</dt><dd>{m.open}</dd></div>
        </dl>
      </section>
    </div>
    <Heatmap cells={data.heatmap} />
    <section className="surface ops-panel"><div className="ops-heading"><h2>{t('Facility comparison')}</h2><p>{t('Current published schedules and reservation records.')}</p></div>
      {data.facilities.length ? <div className="table-region" tabIndex={0} role="region" aria-label={t('Facility comparison')}>
        <table><thead><tr>{['Facility', 'Booking value', 'Confirmed', 'Offered minutes', 'Booked minutes', 'Occupancy'].map(col => <th key={col} scope="col">{t(col)}</th>)}</tr></thead>
          <tbody>{data.facilities.map(item => <tr key={item.id}><th scope="row">{item.name}{item.is_sample && <small>{t('Sample venue')}</small>}</th>
            <td>{money(item.booking_value)}</td><td>{number(item.confirmed)}</td><td>{number(item.offered_minutes)}</td>
            <td>{number(item.booked_minutes)}</td><td>{rate(item.occupancy_rate)}</td></tr>)}</tbody></table>
      </div> : <p className="ops-empty">{t('No facilities in this scope.')}</p>}
      {data.facility_count > data.facilities.length && <p>{t('Download CSV for the full facility comparison.')}</p>}
    </section>
    <section className="surface ops-panel"><div className="ops-heading"><h2>{t('Mock payment ledger')}</h2>
      <p>{t('Simulated event volume. No real money was processed.')}</p></div>
      {data.payments.length ? <div className="table-region" tabIndex={0} role="region" aria-label={t('Mock payment ledger')}>
        <table><thead><tr>{['Source', 'Simulated volume', 'Mock refunds', 'Net simulated volume', 'Successful events', 'Failed events', 'Refund events'].map(col => <th scope="col" key={col}>{t(col)}</th>)}</tr></thead>
          <tbody>{data.payments.map(entry => <tr key={entry.source}><th scope="row">{t(entry.source === 'match' ? 'Open matches' : 'Private splits')}</th>
            <td>{money(entry.simulated_volume)}</td><td>{money(entry.simulated_refunds)}</td><td>{money(entry.simulated_net)}</td>
            <td>{entry.success_events}</td><td>{entry.failed_events}</td><td>{entry.refund_events}</td></tr>)}</tbody>
        </table>
      </div> : <p className="ops-empty">{t('No mock payment events in this period.')}</p>}
      <dl className="ops-stat-list">
        <div><dt>{t('Owner earnings estimate (gross completed booking value)')}</dt><dd>{money(data.owner_earnings_estimate)}</dd></div>
        <div><dt>{t('Platform revenue')}</dt><dd>{t('Untracked')}</dd></div>
      </dl>
    </section>
  </>
}

function AnalyticsContent({ admin }: { admin: boolean }) {
  const [query, setQuery] = useSearchParams()
  const range = new URLSearchParams()
  for (const key of ['start', 'end', 'facility']) {
    const value = query.get(key)
    if (value) range.set(key, value)
  }
  const path = admin ? '/admin/analytics/' : '/owner/analytics/'
  const venues = useResource<OwnedFacility[]>(admin ? null : '/owner/facilities/')
  const all = useResource<Page<OwnedFacility>>(admin ? '/admin/records/facilities/?page_size=100' : null)
  const report = useResource<Analytics>(path + '?' + range)
  const today = almatyToday()
  const choices = admin
    ? all.result.status === 'ready' ? all.result.data.results : []
    : venues.result.status === 'ready' ? venues.result.data : []
  return <>
    <div className="business-intro ops-heading"><span className="eyebrow">{admin ? t("OYNA ADMIN") : t("OYNA BUSINESS")}</span><h1>{t('Analytics')}</h1>
      <p>{t(admin ? 'Platform-wide reservation and simulated payment activity.' : 'Track your facilities, reservations and match outcomes.')}</p></div>
    <form className="surface ops-filters analytics-filters" key={range.toString()} onSubmit={event => {
      event.preventDefault()
      const next = new URLSearchParams()
      for (const [key, value] of new FormData(event.currentTarget)) if (value) next.set(key, String(value))
      setQuery(next)
    }}>
      <Field label={t("Start date")}>{id => <input type="date" id={id} name="start" required defaultValue={range.get('start') ?? shiftDay(today, -29)} />}</Field>
      <Field label={t("End date")}>{id => <input type="date" id={id} name="end" required defaultValue={range.get('end') ?? today} />}</Field>
      <Field label={t("Facility")}>{id => <select name="facility" id={id} defaultValue={range.get('facility') ?? ''} key={choices.length}>
        <option value="">{t('All facilities')}</option>
        {range.get('facility') && !choices.some(item => item.id === range.get('facility')) && <option value={range.get('facility')!}>{t('Selected facility')}</option>}
        {choices.map(venue => <option key={venue.id} value={venue.id}>{venue.name}</option>)}
      </select>}</Field>
      <button className="button button-primary" type="submit">{t('Apply filters')}</button>
      {report.result.status === 'ready' && <a className="button button-outline" href={`/api/v1${path}export/?${range}`}>{t('Download CSV')}</a>}
    </form>
    {report.result.status === 'error' && report.result.error.status === 403 ?
      <Feedback title={t('Analytics access is restricted')} error><p>{t(report.result.error.message)}</p></Feedback> :
      <ResourcePanel label={t('analytics')} resource={report}>{data => <AnalyticsReport data={data} />}</ResourcePanel>}
  </>
}

export function AnalyticsPage({ admin = false }: { admin?: boolean }) {
  return <BusinessLayout role={admin ? 'ADMIN' : 'OWNER'}><AnalyticsContent admin={admin} /></BusinessLayout>
}
