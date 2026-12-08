import { t } from '../../shared/i18n'
import { almatyToday, displayDay, localTime, shiftDay } from '../../shared/almaty'
import { Field } from '../../shared/Form'
import { stateLabels } from './types'
import type { Slot } from './types'

export function DateControl({ date, onChange }: { date: string; onChange: (day: string) => void }) {
  const today = almatyToday()
  return <div className="date-control">
    <div className="date-buttons">
      <button className="button button-outline date-arrow" aria-label={t("Previous day")} type="button" disabled={date <= today} onClick={() => onChange(shiftDay(date, -1))}>‹</button>
      <strong className="date-label" aria-live="polite">{displayDay(date)}</strong>
      <button className="button button-outline date-arrow" aria-label={t("Next day")} type="button" disabled={date >= '9998-12-31'} onClick={() => onChange(shiftDay(date, 1))}>›</button>
    </div>
    <Field label={t("Jump to date")}>{id => <input id={id} aria-label={t("Jump to date")} type="date" min={today} max="9998-12-31" value={date} onChange={event => {
      if (event.currentTarget.validity.valid && event.currentTarget.value) onChange(event.currentTarget.value)
    }} />}</Field>
  </div>
}

export function SlotStatus({ state }: { state: Slot['availability'] }) {
  return <span className={`pill status-${state.toLowerCase()}`}>{t(stateLabels[state])}</span>
}

export function SlotTime({ slot }: { slot: Pick<Slot, 'starts_at' | 'ends_at'> }) {
  return <>{localTime(slot.starts_at)}–{localTime(slot.ends_at)}</>
}
