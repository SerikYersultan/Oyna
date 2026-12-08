import { t } from '../../shared/i18n'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { almatyToday, money, utcFromLocal } from '../../shared/almaty'
import { Feedback } from '../../shared/Feedback'
import { Field } from '../../shared/Form'
import { ResourcePanel } from '../../shared/ResourcePanel'
import { useMutation } from '../../shared/useMutation'
import { useResource } from '../../shared/useResource'
import { BusinessLayout } from '../business/Business'
import { MutationFeedback } from '../community/CommunityUI'
import { days } from '../community/types'
import type { OwnedFacility } from '../facilities/types'

type Rule = {
  id: string; label: string; weekday: number; start_minute: number; end_minute: number
  hourly_price_kzt: number; priority: number; enabled: boolean
  effective_from: string | null; effective_through: string | null
}
type Pricing = { hourly_price_kzt: number; rules: Rule[] }
type Preview = { hourly_price_kzt: number; rule: Rule | null; source: 'RULE' | 'BASE' | 'SLOT_OVERRIDE'; starts_at: string; timezone: string; duration_minutes: number | null; total_price_kzt: number | null }
const time = (minutes: number) => [Math.floor(minutes / 60), minutes % 60].map(number => String(number).padStart(2, '0')).join(':')
const minutesFrom = (value: string) => value.split(':').reduce((minutes, part) => minutes * 60 + Number(part), 0)
const hourly = (value: number) => `${money(value)} / hr`
const MAX_RATE = 2_147_483_647

function WeeklySchedule({ rules, edit }: { rules: Rule[]; edit: (rule: Rule) => void }) {
  return <section className="surface community-section pricing-schedule">
    <div><h2>{t("Weekly rate schedule")}</h2><p className="muted">{t("Asia/Almaty · Higher priorities take precedence.")}</p></div>
    {days.map((day, index) => {
      const dayRules = rules.filter(rule => rule.weekday === index)
      return <div className={`pricing-day ${index > 4 ? 'pricing-weekend' : ''}`} key={day}>
        <h3>{day}</h3>
        <div className="pricing-windows">
          {dayRules.length === 0 && <p className="muted">{t("Base rate")}</p>}
          {dayRules.map(rule => <button className={`pricing-window ${rule.enabled ? '' : 'pricing-disabled'}`} key={rule.id} onClick={() => edit(rule)}>
            <span><strong>{rule.label}</strong><small>{time(rule.start_minute)}–{time(rule.end_minute)} {t("· Priority")} {rule.priority}{rule.enabled ? '' : ` · ${t("Disabled")}`}</small>
              {(rule.effective_from || rule.effective_through) && <small>{rule.effective_from || t("Any start")} → {rule.effective_through || t("No end")}</small>}</span>
            <strong>{hourly(rule.hourly_price_kzt)}</strong>
          </button>)}
        </div>
      </div>
    })}
  </section>
}

function RuleEditor({ original, defaultPrice, endpoint, save, close }: {
  original: Rule | null; defaultPrice: number; endpoint: string; save: (rule: Rule) => void; close: () => void
}) {
  const [rule, setRule] = useState<Omit<Rule, 'id'>>(original ?? {
    label: '', weekday: 0, start_minute: 1080, end_minute: 1260, hourly_price_kzt: defaultPrice,
    priority: 10, effective_from: null, effective_through: null, enabled: true,
  })
  const [start, setStart] = useState(time(rule.start_minute))
  const [end, setEnd] = useState(time(rule.end_minute === 1440 ? 1380 : rule.end_minute))
  const [midnight, setMidnight] = useState(rule.end_minute === 1440)
  const mutation = useMutation()
  const patch = (value: Partial<Rule>) => setRule(previous => ({ ...previous, ...value }))
  return <form className="surface community-section pricing-editor" aria-label={original ? t("Edit pricing rule") : t("New pricing rule")} onSubmit={async event => {
    event.preventDefault()
    const { label, weekday, hourly_price_kzt, priority, enabled, effective_from, effective_through } = rule
    const response = await mutation.submit<Rule>(endpoint + 'rules/' + (original ? `${original.id}/` : ''), {
      label, weekday, hourly_price_kzt, priority, enabled, effective_from, effective_through,
      start_minute: minutesFrom(start), end_minute: midnight ? 1440 : minutesFrom(end),
    }, { method: original ? 'PUT' : 'POST' })
    if (response) save(response.data)
  }}>
    <h2>{original ? t("Edit pricing rule") : t("New pricing rule")}</h2>
    <fieldset disabled={mutation.busy} className="community-form-fields">
      <Field label={t("Rule name")}>{id => <input id={id} placeholder={t("Evening peak")} maxLength={60} required value={rule.label} onChange={event => patch({ label: event.target.value })} />}</Field>
      <div className="community-pair">
        <Field label={t("Day of week")}>{id => <select id={id} value={rule.weekday} onChange={event => patch({ weekday: Number(event.target.value) })}>
          {days.map((day, index) => <option value={index} key={day}>{t(day)}</option>)}
        </select>}</Field>
        <Field label={t("Hourly rate (KZT)")}>{id => <input id={id} type="number" min={1} max={MAX_RATE} step={1} required value={rule.hourly_price_kzt || ''} onChange={event => patch({ hourly_price_kzt: Number(event.target.value) })} />}</Field>
      </div>
      <div className="community-pair">
        <Field label={t("Start time")}>{id => <input id={id} type="time" required value={start} onChange={event => setStart(event.target.value)} />}</Field>
        <Field label={t("End time")}>{id => <input id={id} type="time" disabled={midnight} required={!midnight} value={end} onChange={event => setEnd(event.target.value)} />}</Field>
      </div>
      <label className="check-row"><input type="checkbox" checked={midnight} onChange={event => setMidnight(event.target.checked)} /> {t("End at midnight")}</label>
      <div className="community-pair">
        <Field label={t("Starts on (optional)")}>{id => <input id={id} type="date" value={rule.effective_from ?? ''} onChange={event => patch({ effective_from: event.target.value || null })} />}</Field>
        <Field label={t("Ends on (optional)")}>{id => <input id={id} type="date" value={rule.effective_through ?? ''} onChange={event => patch({ effective_through: event.target.value || null })} />}</Field>
      </div>
      <Field label={t("Priority")} help={t("0–100. Enabled rules at the same priority may not overlap.")}>{id =>
        <input id={id} type="number" min={0} max={100} step={1} required value={rule.priority} onChange={event => patch({ priority: Number(event.target.value) })} />}
      </Field>
      <label className="check-row"><input type="checkbox" checked={rule.enabled} onChange={event => patch({ enabled: event.target.checked })} /> {t("Rule enabled")}</label>
    </fieldset>
    <MutationFeedback {...mutation} />
    <div className="action-row"><button type="submit" className="button button-primary" disabled={mutation.busy}>{t("Save pricing rule")}</button>
      <button type="button" className="button button-outline" disabled={mutation.busy} onClick={close}>{t("Close editor")}</button></div>
  </form>
}

function PricePreview({ endpoint }: { endpoint: string }) {
  const [query, setQuery] = useState<string | null>(null)
  const resource = useResource<Preview>(query)
  return <section className="surface community-section pricing-preview">
    <div><h2>{t("Effective price preview")}</h2><p className="muted">{t("Check which tariff applies at a selected start time.")}</p></div>
    <form className="community-form-fields" onSubmit={event => {
      event.preventDefault()
      const fields = new FormData(event.currentTarget)
      const start = utcFromLocal(String(fields.get('date')), String(fields.get('time')))
      const path = endpoint + 'preview/?starts_at=' + encodeURIComponent(start)
      if (path === query) resource.retry()
      else setQuery(path)
    }}>
      <div className="community-pair">
        <Field label={t("Preview date")}>{id => <input id={id} name="date" type="date" defaultValue={almatyToday()} required />}</Field>
        <Field label={t("Preview time")}>{id => <input id={id} name="time" type="time" defaultValue="18:00" required />}</Field>
      </div>
      <button className="button button-outline" type="submit">{t("Preview rate")}</button>
    </form>
    {query && <ResourcePanel resource={resource} label={t("effective rate")}>{result =>
      <div className="pricing-result" role="status"><span className="eyebrow">{result.rule?.label ?? (result.source === 'SLOT_OVERRIDE' ? t("Published slot override") : t("Base rate"))}</span><strong>{hourly(result.hourly_price_kzt)}</strong>
        {result.total_price_kzt !== null && <p>{money(result.total_price_kzt)} {t("for the published")} {result.duration_minutes}{t("-minute slot")}</p>}</div>
    }</ResourcePanel>}
  </section>
}

function PricingWorkspace({ initial, endpoint }: { initial: Pricing; endpoint: string }) {
  const [pricing, setPricing] = useState(initial)
  const [base, setBase] = useState(String(initial.hourly_price_kzt))
  const [editor, setEditor] = useState<Rule | null | undefined>()
  const [notice, setNotice] = useState('')
  const [previewVersion, setPreviewVersion] = useState(0)
  const mutation = useMutation()

  function openEditor(rule: Rule | null) {
    setNotice('')
    setEditor(rule)
    requestAnimationFrame(() => document.querySelector<HTMLElement>('.pricing-editor input')?.focus())
  }

  function saved(rule: Rule) {
    setPricing(previous => ({ ...previous, rules: [...previous.rules.filter(row => row.id !== rule.id), rule]
      .sort((a, b) => a.start_minute - b.start_minute || b.priority - a.priority) }))
    setEditor(undefined)
    setNotice('Pricing rule saved.')
    setPreviewVersion(version => version + 1)
  }

  return <div className="pricing-workspace">
    <div className="pricing-grid">
      <section className="surface community-section">
        <div><h2>{t("Base hourly rate")}</h2><p className="muted">{t("Used when no enabled rule applies. Existing reservations keep their agreed price.")}</p></div>
        <form className="community-form-fields" onSubmit={async event => {
          event.preventDefault()
          const response = await mutation.submit<{ hourly_price_kzt: number }>(endpoint, { hourly_price_kzt: Number(base) }, { method: 'PATCH', notice: 'Base rate updated.' })
          if (response) {
            setPricing(previous => ({ ...previous, ...response.data }))
            setPreviewVersion(version => version + 1)
          }
        }}>
          <Field label={t("Base rate (KZT per hour)")}>{id => <input type="number" id={id} required min={1} max={MAX_RATE} step={1} value={base} onChange={event => setBase(event.target.value)} />}</Field>
          <button type="submit" className="button button-primary" disabled={mutation.busy || Number(base) === pricing.hourly_price_kzt}>{t("Save base rate")}</button>
        </form>
        <MutationFeedback {...mutation} />
      </section>
      <PricePreview key={previewVersion} endpoint={endpoint} />
    </div>
    <div className="pricing-actions"><button type="button" className="button button-primary" onClick={() => openEditor(null)}>{t("New pricing rule")}</button></div>
    {notice && <p className="message" role="status">{t(notice)}</p>}
    {editor !== undefined && <RuleEditor key={editor?.id ?? 'new'} original={editor} defaultPrice={pricing.hourly_price_kzt} endpoint={endpoint} save={saved} close={() => setEditor(undefined)} />}
    <WeeklySchedule rules={pricing.rules} edit={openEditor} />
  </div>
}

function VenuePricing({ id }: { id: string }) {
  const endpoint = `/owner/facilities/${id}/pricing/`
  const resource = useResource<Pricing>(endpoint)
  return <ResourcePanel resource={resource} label={t("venue pricing")}>{data => <PricingWorkspace initial={data} endpoint={endpoint} />}</ResourcePanel>
}

function PricingContent() {
  const venues = useResource<OwnedFacility[]>('/owner/facilities/')
  const [params, setParams] = useSearchParams()
  return <>
    <div className="business-intro"><span className="eyebrow">{t("OYNA BUSINESS")}</span><h1>{t("Pricing")}</h1>
      <p className="muted">{t("Manage base, peak and off-peak rates for private reservations.")}</p></div>
    <ResourcePanel resource={venues} label={t("facilities")}>{items => {
      if (!items.length) return <Feedback title={t("No facilities to price")} />
      const selected = items.find(venue => venue.id === params.get('venue')) ?? items[0]
      return <>
        <div className="surface community-section pricing-venue">
          <Field label={t("Facility")}>{id => <select id={id} value={selected.id} onChange={event => setParams({ venue: event.target.value })}>
            {items.map(venue => <option key={venue.id} value={venue.id}>{venue.name}</option>)}
          </select>}</Field>
          <p className="muted">{t("Times are local to Almaty.")}</p>
        </div>
        <VenuePricing key={selected.id} id={selected.id} />
      </>
    }}</ResourcePanel>
  </>
}

export function PricingPage() {
  return <BusinessLayout role="OWNER"><PricingContent /></BusinessLayout>
}
