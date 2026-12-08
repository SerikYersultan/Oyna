import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { almatyToday, shiftDay } from '../src/shared/almaty'

const captain = 'sprint5.captain@example.test'
const owner = 'owner@demo.example.test'
const admin = 'admin@demo.example.test'
const player = 'sprint5.keeper@example.test'
const password = () => {
  if (!process.env.OYNA_DEMO_PASSWORD) throw new Error('Load OYNA_DEMO_PASSWORD from the local .env first.')
  return process.env.OYNA_DEMO_PASSWORD
}
const name = 'Demo Astana Padel'

async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password())
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL('/profile')
}

async function facility(page: Page) {
  const response = await page.request.get('/api/v1/facilities/?city=astana&sport=padel')
  expect(response.status()).toBe(200)
  const data = await response.json() as { count: number; results: { id: string; name: string }[] }
  expect(data.results).toHaveLength(1)
  expect(data.results[0].name).toBe(name)
  return data.results[0].id
}

async function capture(page: Page, image: string, fullPage = false) {
  if (process.env.OYNA_SPRINT_6_SCREENSHOTS !== '1') return
  const folder = resolve('../docs/sprint-6')
  await mkdir(folder, { recursive: true })
  await page.evaluate(async () => { await document.fonts.ready; window.scrollTo(0, 0) })
  await page.screenshot({ path: resolve(folder, image + '.png'), fullPage, animations: 'disabled' })
}

async function responsive(page: Page, section: string) {
  for (const width of [1440, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: width < 600 ? 844 : 1050 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await capture(page, `${section}-${width}`, width === 390)
  }
  await page.setViewportSize({ width: 1440, height: 1050 })
}
async function axe(page: Page) {
  const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(report.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(node => node.target) }))).toEqual([])
}

test('R2-02 and S6 locale filter multi-sport venues and persist Russian, Kazakh and theme settings', async ({ page }) => {
  test.setTimeout(60_000)
  await page.goto('/')
  await expect(page.getByRole('navigation', { name: 'Browse sports' }).getByText('Badminton')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Find a team' })).toBeVisible()
  await capture(page, 'homepage-1440')
  await page.getByRole('navigation', { name: 'Browse sports' }).getByRole('link', { name: 'Padel' }).click()
  await page.getByLabel('City', { exact: true }).selectOption('astana')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
  await expect(page.getByRole('article')).toHaveCount(1)
  await responsive(page, 'catalog')
  const catalogUrl = page.url()
  const select = page.locator('.language-select')
  await select.selectOption('ru')
  await expect(page.locator('html')).toHaveAttribute('lang', 'ru')
  await expect(page.getByRole('heading', { name: 'Спортивные площадки' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Применить фильтры' })).toBeVisible()
  await expect(page.getByLabel('Вид спорта', { exact: true })).toHaveValue('padel')
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible()
  await expect(page.getByText(/10\s100 ₸/)).toBeVisible()
  await capture(page, 'catalog-russian')
  await select.selectOption('kk')
  await page.getByRole('button', { name: /Тақырып.*күңгірт/ }).click()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang', 'kk')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.getByRole('heading', { name: 'Спорт алаңдары' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Ашық матчтар' }).first()).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await capture(page, 'catalog-kazakh-dark', true)
  await axe(page)
  await page.goto('/login')
  await expect(page.getByRole('button', { name: 'Кіру', exact: true })).toBeVisible()
  await expect(page.getByLabel('Құпиясөз')).toBeVisible()
  await page.goto(catalogUrl)
  await select.selectOption('en')
  await page.getByRole('link', { name: `View venue: ${name}` }).click()
  await expect(page.getByText('Glass walls')).toBeVisible()
  await expect(page.getByText('Illustrative location for a fictional venue')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Open matches', exact: true })).toHaveCount(0)
  await capture(page, 'padel-venue')
})

test('R2-02 and R2-07 book an Astana padel venue and manage persisted notifications', async ({ page, browser }) => {
  await login(page, captain)
  const id = await facility(page)
  const date = shiftDay(almatyToday(), 2)
  await page.goto(`/facilities/${id}?date=${date}`)
  await page.getByRole('button', { name: /14:00.*Available/ }).click()
  await page.getByRole('link', { name: 'Review reservation' }).click()
  await expect(page.getByRole('heading', { name: 'Review your reservation' })).toBeVisible()
  await page.getByRole('button', { name: 'Confirm reservation' }).click()
  await expect(page.getByRole('heading', { name: 'Reservation confirmed' })).toBeVisible()
  const booking = new URL(page.url()).pathname
  await page.getByRole('link', { name: /^Notifications/ }).click()
  const notice = page.getByRole('listitem').filter({ has: page.locator(`a[href="${booking}"]`) })
  await expect(notice).toContainText('Booking confirmed')
  await responsive(page, 'notifications')
  await notice.getByRole('button', { name: 'Mark read', exact: true }).click()
  await expect(notice.getByRole('button', { name: 'Mark unread' })).toBeVisible()
  await page.getByRole('button', { name: 'Mark all as read' }).click()
  await expect(page.getByRole('button', { name: 'Mark all as read' })).toBeDisabled()
  await page.getByRole('link', { name: 'Preferences', exact: true }).click()
  await page.getByRole('checkbox', { name: 'Team invitation', exact: true }).uncheck()
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByText('Notification preferences saved.')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('checkbox', { name: 'Team invitation', exact: true })).not.toBeChecked()
  await capture(page, 'notification-preferences')
  const guest = await browser.newContext()
  try {
    const response = await guest.request.get('/api/v1/notifications/')
    expect(response.status()).toBe(401)
  } finally { await guest.close() }
})

test('R2-06 verified review, safe text, owner response, report and moderator action', async ({ page, browser }) => {
  test.setTimeout(65_000)
  await login(page, captain)
  const id = await facility(page)
  const url = `/facilities/${id}/reviews`
  await page.goto(url)
  await expect(page.getByText('4.5', { exact: false }).first()).toBeVisible()
  await responsive(page, 'reviews')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await capture(page, 'reviews-dark')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await page.getByRole('button', { name: 'Write a review' }).click()
  const dialog = page.getByRole('dialog', { name: 'Write a review' })
  await expect(dialog.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await dialog.getByRole('radio', { name: '4 ★' }).check()
  const text = 'QA verified feedback <img src=x onerror=alert(1)>'
  const feedback = dialog.getByLabel('Written feedback (optional)')
  await feedback.fill('The indoor court was well lit and the booking was easy to find.')
  await capture(page, 'review-submission')
  await feedback.fill(text)
  await dialog.getByRole('button', { name: 'Save review' }).click()
  await expect(page.getByText('Review saved.')).toBeVisible()
  const reviewed = page.getByRole('article').filter({ hasText: text })
  await expect(reviewed).toBeVisible()
  await expect(reviewed.locator('img')).toHaveCount(0)

  const ownerContext = await browser.newContext()
  const adminContext = await browser.newContext()
  try {
    const business = await ownerContext.newPage()
    await login(business, owner)
    await business.goto(url)
    const detail = business.getByRole('article').filter({ hasText: text })
    await detail.getByRole('button', { name: 'Respond' }).click()
    await business.getByRole('dialog').getByLabel('Response').fill('A QA owner response.')
    await business.getByRole('button', { name: 'Save response' }).click()
    await expect(detail.getByText('A QA owner response.')).toBeVisible()
    await detail.getByRole('button', { name: 'Report review' }).click()
    await business.getByRole('dialog').getByLabel('Report reason').fill('QA request for review moderation.')
    await business.getByRole('button', { name: 'Send report' }).click()
    await expect(business.getByText('Report sent.')).toBeVisible()

    const control = await adminContext.newPage()
    await login(control, admin)
    await control.goto('/admin/reviews?q=QA+verified+feedback')
    await control.getByRole('button', { name: 'Moderate' }).click()
    const decision = control.getByRole('dialog')
    await decision.getByLabel('Decision').selectOption('HIDDEN')
    await decision.getByLabel('Reason', { exact: true }).fill('Synthetic review moderation check.')
    await decision.getByLabel('I confirm this action').check()
    await capture(control, 'review-moderation')
    await decision.getByRole('button', { name: 'Confirm action' }).click()
    await expect(control.getByText('Decision saved.')).toBeVisible()
    await control.goto('/admin/reports?q=QA+request')
    await expect(control.getByRole('button', { name: 'Resolve' })).toBeVisible()
    await capture(control, 'complaints')
    await control.getByRole('button', { name: 'Resolve' }).click()
    const resolution = control.getByRole('dialog', { name: 'Confirm report decision' })
    await resolution.getByLabel('Decision', { exact: true }).selectOption('RESOLVED')
    await resolution.getByLabel('Reason', { exact: true }).fill('The synthetic review was hidden.')
    await resolution.getByLabel('I confirm this action').check()
    await resolution.getByRole('button', { name: 'Confirm action' }).click()
    await expect(control.getByRole('cell', { name: 'Resolved' })).toBeVisible()

    await page.reload()
    await expect(page.getByText(text)).toHaveCount(0)
    await expect(page.getByText('4.5', { exact: false }).first()).toBeVisible()
    await page.goto('/notifications')
    await expect(page.getByRole('listitem').filter({ hasText: 'Review moderation' }).first()).toContainText('Hidden')
  } finally {
    await ownerContext.close()
    await adminContext.close()
  }
})

test('R2-05 owner analytics uses real totals, compares facilities and exports CSV', async ({ page }) => {
  test.setTimeout(65_000)
  await login(page, owner)
  const id = await facility(page)
  const start = shiftDay(almatyToday(), -8)
  const end = shiftDay(almatyToday(), 3)
  await page.goto(`/owner/analytics?facility=${id}&start=${start}&end=${end}`)
  await expect(page.getByRole('heading', { name: 'Analytics', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Weekly occupancy' })).toBeVisible()
  await expect(page.getByRole('table').filter({ hasText: name })).toBeVisible()
  await expect(page.getByText('Owner earnings estimate', { exact: false })).toBeVisible()
  const data = await (await page.request.get('/api/v1/owner/analytics/' + new URL(page.url()).search)).json()
  expect(data.bookings.completed).toBe(3)
  expect(data.bookings.cancelled).toBe(1)
  expect(data.bookings.booking_value).toBeGreaterThan(30_300)
  expect(data.occupancy.total.offered_minutes).toBeGreaterThan(data.occupancy.total.booked_minutes)
  await responsive(page, 'analytics')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await capture(page, 'analytics-dark', true)
  await axe(page)
  const download = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download CSV' }).click()
  expect((await download).suggestedFilename()).toBe('oyna-analytics.csv')
  await page.getByLabel('Start date').fill(shiftDay(almatyToday(), -12))
  await page.getByLabel('End date').fill(shiftDay(almatyToday(), -10))
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByText('No bookings in this period.')).toBeVisible()
  await page.goto(`/owner/analytics?start=${start}&end=${end}`)
  const comparison = page.getByRole('region', { name: 'Facility comparison', exact: true })
  await expect(comparison.getByRole('row').filter({ hasText: /Arena 01/ })).toBeVisible()
  await comparison.locator('thead').scrollIntoViewIfNeeded()
  if (process.env.OYNA_SPRINT_6_SCREENSHOTS === '1') {
    await page.screenshot({ path: resolve('../docs/sprint-6/facility-comparison.png'), animations: 'disabled' })
  }
})

test('S6 admin searches, suspends and reactivates a player, then inspects audit records', async ({ page, browser }) => {
  await login(page, admin)
  await page.goto('/admin')
  await expect(page.getByRole('heading', { name: 'Platform overview' })).toBeVisible()
  await responsive(page, 'admin')
  await axe(page)
  await page.getByRole('navigation', { name: 'Admin workspace' }).getByRole('link', { name: 'Users' }).click()
  await page.getByLabel('Search records').fill(player)
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('row').filter({ hasText: player })).toHaveCount(1)
  await capture(page, 'admin-users')
  const context = await browser.newContext()
  try {
    const account = await context.newPage()
    await login(account, player)
    await page.getByRole('button', { name: 'Suspend', exact: true }).click()
    const suspend = page.getByRole('dialog')
    await suspend.getByLabel('Reason', { exact: true }).fill('QA suspension and reactivation.')
    await suspend.getByLabel('I confirm this action').check()
    await capture(page, 'admin-suspend')
    await suspend.getByRole('button', { name: 'Confirm action' }).click()
    await expect(page.getByRole('cell', { name: 'Suspended' })).toBeVisible()
    expect((await context.request.get('/api/v1/auth/me/')).status()).toBe(401)
    await page.getByRole('button', { name: 'Reactivate', exact: true }).click()
    const reactivate = page.getByRole('dialog')
    await reactivate.getByLabel('Reason', { exact: true }).fill('QA reactivation complete.')
    await reactivate.getByLabel('I confirm this action').check()
    await reactivate.getByRole('button', { name: 'Confirm action' }).click()
    await expect(page.getByRole('cell', { name: 'Active' })).toBeVisible()
    await page.goto('/admin/audit?q=QA+reactivation')
    await expect(page.getByRole('row').filter({ hasText: 'Account state' })).toHaveCount(1)
    await page.getByText('Details', { exact: true }).last().click()
    await expect(page.getByText('QA reactivation complete.')).toBeVisible()
    await capture(page, 'admin-audit')
    expect((await context.request.get('/api/v1/admin/overview/')).status()).toBe(401)
    await page.goto('/admin/facilities?q=Demo+Astana+Padel')
    await expect(page.getByRole('button', { name: 'Review Demo Astana Padel' })).toBeVisible()
    await capture(page, 'admin-facilities')
    await page.goto('/admin/match-payments')
    await expect(page.getByRole('table')).toBeVisible()
    await expect(page.getByText('Simulated event volume. No real money was processed.')).toBeVisible()
    await capture(page, 'admin-mock-payments')
    await page.goto('/admin/bookings')
    await expect(page.getByRole('table')).toBeVisible()
    await capture(page, 'admin-bookings')
    await page.goto('/admin')
    await expect(page.getByRole('heading', { name: 'Platform overview' })).toBeVisible()
    await page.getByRole('button', { name: 'Switch to dark theme' }).click()
    await capture(page, 'admin-dark')
  } finally { await context.close() }
})
