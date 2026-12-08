import { randomUUID } from 'node:crypto'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { almatyToday, shiftDay } from '../src/shared/almaty'

const arena = '20000000-0000-4000-8000-000000000001'
const urban = '20000000-0000-4000-8000-000000000002'
const day = () => shiftDay(almatyToday(), 1)
const history = (page: Page) => page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'My bookings' })

function demoPassword() {
  const value = process.env.OYNA_DEMO_PASSWORD
  if (!value) throw new Error('Load the demo password from .env before browser QA.')
  return value
}

async function signIn(page: Page, role: 'player' | 'owner') {
  await page.getByLabel('Email address').fill(`${role}@demo.example.test`)
  await page.getByLabel('Password', { exact: true }).fill(demoPassword())
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

async function write(context: APIRequestContext, path: string, data: object, method = 'POST', key = randomUUID()) {
  const csrf = await context.get('/api/v1/auth/csrf/')
  const { csrfToken } = await csrf.json()
  return context.fetch('/api/v1' + path, { method, data, headers: { 'X-CSRFToken': csrfToken, 'Idempotency-Key': key } })
}

async function slotAt(context: APIRequestContext, venue: string, hour: number) {
  const response = await context.get(`/api/v1/facilities/${venue}/availability/?date=${day()}`)
  const { slots } = await response.json() as { slots: { id: string; starts_at: string; total_price_kzt: number }[] }
  const slot = slots.find(item => new Intl.DateTimeFormat('en-GB', {
    hour: 'numeric', hourCycle: 'h23', timeZone: 'Asia/Almaty',
  }).format(new Date(item.starts_at)) === String(hour).padStart(2, '0'))
  if (!slot) throw new Error(`No QA slot at hour ${hour}`)
  return slot
}

async function screenshot(page: Page, name: string, fullPage = false) {
  if (process.env.OYNA_SPRINT_3_SCREENSHOTS !== '1') return
  const folder = resolve('../docs/sprint-3')
  await mkdir(folder, { recursive: true })
  await page.evaluate(async () => {
    await document.fonts.ready
    window.scrollTo(0, 0)
    await new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))
  })
  await page.screenshot({ path: resolve(folder, name + '.png'), fullPage, animations: 'disabled' })
}

async function axe(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(result.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(node => node.target) }))).toEqual([])
}

test('US-06 and US-08 search through confirmation, owner history, and cancellation', async ({ page, browser }) => {
  await page.goto('/facilities')
  await page.getByLabel('Search venue').fill('Arena 01')
  await page.getByLabel('Date (Almaty)').fill(day())
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await page.getByRole('link', { name: 'View pitch: Arena 01' }).click()
  await page.getByRole('button', { name: /10:00.*Available/ }).click()
  await page.getByRole('link', { name: 'Review reservation' }).click()
  await expect(page.getByRole('heading', { name: 'Review your reservation' })).toBeVisible()
  await page.getByRole('link', { name: 'Sign in to reserve' }).click()
  await signIn(page, 'player')
  await expect(page).toHaveURL(/\/facilities\/.*\/reserve\?/)
  await expect(page.getByRole('heading', { name: 'Booking summary' })).toBeVisible()
  let writes = 0
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/bookings/') writes += 1
  })
  await page.getByRole('button', { name: 'Confirm reservation' }).click({ clickCount: 2 })
  await expect(page.getByRole('heading', { name: 'Reservation confirmed' })).toBeVisible()
  expect(writes).toBe(1)
  const bookingURL = page.url()
  await screenshot(page, 'confirmation')

  const owner = await browser.newPage()
  try {
    await owner.goto('/login')
    await signIn(owner, 'owner')
    await expect(owner).toHaveURL('/profile')
    await owner.getByRole('link', { name: 'Open Oyna Business' }).click()
    const indicator = owner.getByRole('link', { name: /Upcoming reservations/ })
    const upcoming = await owner.request.get('/api/v1/owner/bookings/?period=upcoming&page_size=1')
    expect(upcoming.status()).toBe(200)
    const { count } = await upcoming.json()
    expect(count).toBeGreaterThan(0)
    await expect(indicator.locator('strong')).toHaveText(String(count))
    await indicator.click()
    await expect(owner.getByRole('row', { name: /Arena 01.*Demo Player.*Confirmed/ })).toBeVisible()
    await screenshot(owner, 'owner-reservations')
  } finally {
    await owner.close()
  }

  await history(page).click()
  await expect(page.getByRole('article')).toHaveCount(1)
  await expect(page.getByRole('article')).toContainText('12,000 ₸')
  await page.getByRole('link', { name: 'View reservation' }).click()
  await expect(page).toHaveURL(bookingURL)
  const trigger = page.getByRole('button', { name: 'Cancel reservation', exact: true })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Cancel this reservation?' })
  await expect(dialog.getByRole('button', { name: 'Keep reservation' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(trigger).toBeFocused()
  await trigger.click()
  await screenshot(page, 'cancellation-dialog')
  await dialog.getByRole('button', { name: 'Confirm cancellation' }).click()
  await expect(page.getByRole('status')).toContainText('Reservation cancelled.')
  await history(page).click()
  await expect(page.getByText('No upcoming reservations')).toBeVisible()
  await page.getByRole('link', { name: 'Cancelled', exact: true }).click()
  await expect(page.getByRole('article').filter({ hasText: 'Arena 01' }).first()).toBeVisible()
  await page.goto(`/facilities/${arena}?date=${day()}`)
  await expect(page.getByRole('button', { name: /10:00.*Available/ })).toBeEnabled()
})

test('US-07 a competing reservation refreshes a stale checkout', async ({ page, playwright, baseURL }) => {
  const rival = await playwright.request.newContext({ baseURL })
  let bookingId: string | undefined
  try {
    const email = `rival-${randomUUID()}@demo.example.test`
    const password = 'Fictional-Rival-Secret!9274'
    expect((await write(rival, '/auth/register/', { email, password, display_name: 'Fictional Rival' })).status()).toBe(201)
    expect((await write(rival, '/auth/login/', { email, password })).status()).toBe(200)
    await page.goto('/login')
    await signIn(page, 'player')
    await expect(page).toHaveURL('/profile')
    const slot = await slotAt(page.request, urban, 11)
    await page.goto(`/facilities/${urban}/reserve?date=${day()}&slot=${slot.id}`)
    await expect(page.getByRole('button', { name: 'Confirm reservation' })).toBeEnabled()
    const competing = await write(rival, '/bookings/', { slot_id: slot.id })
    expect(competing.status()).toBe(201)
    bookingId = (await competing.json()).id
    const refresh = page.waitForResponse(response => response.url().includes('/availability/'))
    await page.getByRole('button', { name: 'Confirm reservation' }).click()
    expect((await refresh).status()).toBe(200)
    await expect(page.getByRole('heading', { name: 'This time is unavailable' })).toBeVisible()
    await expect(page.getByRole('alert')).toContainText('This time is no longer available.')
    await screenshot(page, 'checkout-conflict')
    await page.getByRole('link', { name: 'See updated availability' }).click()
    await expect(page.getByRole('button', { name: /11:00.*Reserved/ })).toBeDisabled()
  } finally {
    if (bookingId) expect((await write(rival, `/bookings/${bookingId}/cancel/`, {})).status()).toBe(200)
    await rival.dispose()
  }
})

test('US-06 server price changes require explicit confirmation of the new quote', async ({ page, playwright, baseURL }) => {
  const owner = await playwright.request.newContext({ baseURL })
  let changedSlot: string | undefined
  let bookingId: string | undefined
  try {
    expect((await write(owner, '/auth/login/', { email: 'owner@demo.example.test', password: demoPassword() })).status()).toBe(200)
    await page.goto('/login')
    await signIn(page, 'player')
    await expect(page).toHaveURL('/profile')
    const slot = await slotAt(page.request, urban, 14)
    await page.goto(`/facilities/${urban}/reserve?date=${day()}&slot=${slot.id}`)
    await expect(page.getByRole('region', { name: 'Booking summary' })).toContainText('8,000 ₸')
    expect((await write(owner, `/owner/slots/${slot.id}/`, { price_override_kzt: 9500 }, 'PATCH')).status()).toBe(200)
    changedSlot = slot.id
    await page.getByRole('button', { name: 'Confirm reservation' }).click()
    await expect(page.getByRole('alert')).toContainText('The price changed.')
    await expect(page.getByRole('region', { name: 'Booking summary' })).toContainText('9,500 ₸')
    await page.getByRole('button', { name: 'Confirm updated price' }).click()
    await expect(page.getByRole('heading', { name: 'Reservation confirmed' })).toBeVisible()
    bookingId = new URL(page.url()).pathname.split('/').pop()
    await expect(page.getByRole('region', { name: 'Reservation summary' })).toContainText('9,500 ₸')
  } finally {
    if (bookingId) expect((await write(page.request, `/bookings/${bookingId}/cancel/`, {})).status()).toBe(200)
    if (changedSlot) expect((await write(owner, `/owner/slots/${changedSlot}/`, { price_override_kzt: null }, 'PATCH')).status()).toBe(200)
    await owner.dispose()
  }
})

test('Sprint 3 renders checkout and booking history at four widths in light and dark', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto('/login')
  await signIn(page, 'player')
  await expect(page).toHaveURL('/profile')
  const slot = await slotAt(page.request, arena, 17)
  await page.goto(`/facilities/${arena}/reserve?date=${day()}&slot=${slot.id}`)
  await expect(page.getByRole('button', { name: 'Confirm reservation' })).toBeEnabled()

  async function verifyWidths(prefix: string) {
    for (const width of [390, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1050 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      await screenshot(page, `${prefix}-${width}`, width < 850)
      await axe(page)
    }
    await page.getByRole('button', { name: 'Switch to dark theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await screenshot(page, `${prefix}-dark`)
    await axe(page)
    await page.getByRole('button', { name: 'Switch to light theme' }).click()
  }

  await verifyWidths('checkout')
  await page.getByRole('button', { name: 'Confirm reservation' }).click()
  await expect(page.getByRole('heading', { name: 'Reservation confirmed' })).toBeVisible()
  const bookingId = new URL(page.url()).pathname.split('/').pop()
  try {
    await history(page).click()
    await expect(page.getByRole('article')).toHaveCount(1)
    await verifyWidths('my-bookings')
    await page.getByRole('link', { name: 'View reservation' }).click()
    await page.getByRole('button', { name: 'Cancel reservation', exact: true }).click()
    await expect(page.getByRole('dialog')).toBeVisible()
    await axe(page)
    expect(errors).toEqual([])
  } finally {
    expect((await write(page.request, `/bookings/${bookingId}/cancel/`, {})).status()).toBe(200)
  }
})
