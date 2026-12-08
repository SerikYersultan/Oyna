import { translations } from './translations'

export type Language = 'en' | 'ru' | 'kk'
const valid = (value: string | null): value is Language => value === 'en' || value === 'ru' || value === 'kk'

function initial(): Language {
  if (typeof window === 'undefined') return 'en'
  try {
    const value = localStorage.getItem('oyna-language')
    return valid(value) ? value : 'en'
  } catch {
    return 'en'
  }
}

let active = initial()

export const language = () => active

export function changeLanguage(value: Language) {
  active = value
  try { localStorage.setItem('oyna-language', value) } catch { /* the current tab keeps its preference */ }
}

export const locale = () => ({ en: 'en-GB', ru: 'ru-KZ', kk: 'kk-KZ' })[active]
export function t(key: string) {
  if (active === 'en' || !key) return key
  const index = active === 'ru' ? 0 : 1
  if (Object.hasOwn(translations, key)) return translations[key][index]
  const trimmed = key.trim()
  return Object.hasOwn(translations, trimmed) ? key.replace(trimmed, () => translations[trimmed][index]) : key
}

export function dateTime(value: string, options: Intl.DateTimeFormatOptions = { dateStyle: 'medium', timeStyle: 'short' }) {
  return new Intl.DateTimeFormat(locale(), { ...options, timeZone: 'Asia/Almaty' }).format(new Date(value))
}

export function tf(key: string, ...values: unknown[]) {
  return t(key).replace(/\{(\d+)\}/g, (_, index) => String(values[Number(index)] ?? ''))
}

export function localizedError(message: string, code: string) {
  if (active === 'en') return message
  const translated = t(message)
  if (translated !== message) return translated
  if (code === 'NOT_FOUND' || code === 'VALIDATION_ERROR' || code === 'FORBIDDEN' || code === 'AUTH_REQUIRED') {
    return t({
      NOT_FOUND: 'This resource could not be found.',
      VALIDATION_ERROR: 'Check the information you entered.',
      FORBIDDEN: 'You do not have permission to perform this action.',
      AUTH_REQUIRED: 'Authentication credentials were not provided.',
    }[code])
  }
  return t('Could not complete this action.')
}

export function validateMessage(message: string) {
  const localized = t(message)
  if (localized !== message || active === 'en' || /^\d+$/.test(message)) return localized
  return t('Check the information you entered.')
}
