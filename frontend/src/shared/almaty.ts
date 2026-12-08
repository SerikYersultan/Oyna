import { language, locale } from './i18n'
export const ALMATY = 'Asia/Almaty'
const dateFormatter = new Intl.DateTimeFormat('en-CA', { timeZone: ALMATY, year: 'numeric', month: '2-digit', day: '2-digit' })
const timeFormatter = new Intl.DateTimeFormat('en-GB', { timeZone: ALMATY, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const offsetFormatter = new Intl.DateTimeFormat('en-GB', { timeZone: ALMATY, timeZoneName: 'longOffset' })


export function almatyDate(timestamp = new Date()) {
  const values = Object.fromEntries(dateFormatter.formatToParts(timestamp).map(({ type, value }) => [type, value]))
  return `${values.year}-${values.month}-${values.day}`
}
export function almatyToday() {
  return almatyDate()
}
export function shiftDay(day: string, offset: number) {
  const value = new Date(day + 'T12:00:00Z')
  value.setUTCDate(value.getUTCDate() + offset)
  return value.toISOString().slice(0, 10)
}
export function displayDay(day: string) {
  return new Intl.DateTimeFormat(locale(), { timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric' }).format(new Date(day + 'T12:00:00Z'))
}
export function localTime(timestamp: string) {
  return timeFormatter.format(new Date(timestamp))
}
export function utcFromLocal(date: string, time: string) {
  const noon = new Date(date + 'T12:00:00Z')
  const offset = offsetFormatter.formatToParts(noon).find(({ type }) => type === 'timeZoneName')?.value.slice(3) || '+00:00'
  return new Date(`${date}T${time}:00${offset}`).toISOString()
}
export const money = (value: number) => `${value.toLocaleString(language() === 'en' ? 'en-US' : locale())} ₸`

export function calendarDay(value: string | null) {
  const today = almatyToday()
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value < today || value >= '9999-01-01') return today
  const parsed = new Date(value + 'T12:00:00Z')
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value ? value : today
}
