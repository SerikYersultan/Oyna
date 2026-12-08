import { randomUUID } from 'node:crypto'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { almatyToday, money, shiftDay, utcFromLocal } from '../src/shared/almaty'

const venue = '20000000-0000-4000-8000-000000000001'
const captainEmail = 'sprint5.captain@example.test'
const inviteeEmail = 'sprint5.player@example.test'
const ownerEmail = 'owner@demo.example.test'

function password() {
  const value = process.env.OYNA_DEMO_PASSWORD
  if (!value) throw new Error('Load the demo password from the ignored .env.')
  return value
}

async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password())
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL('/profile')
}

async function post(context: APIRequestContext, path: string, data: object) {
  const response = await context.get('/api/v1/auth/csrf/')
  const { csrfToken } = await response.json()
  return context.post('/api/v1' + path, { data, headers: { 'X-CSRFToken': csrfToken, 'Idempotency-Key': randomUUID() } })
}

async function save(page: Page, name: string, fullPage = false) {
  if (process.env.OYNA_SPRINT_5_SCREENSHOTS !== '1') return
  const folder = resolve('../docs/sprint-5')
  await mkdir(folder, { recursive: true })
  await page.evaluate(async () => {
    await document.fonts.ready
    window.scrollTo(0, 0)
    await new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))
  })
  await page.screenshot({ path: resolve(folder, name + '.png'), fullPage, animations: 'disabled' })
}

async function axe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(results.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(node => node.target) }))).toEqual([])
}

async function verifyWidths(page: Page, name: string) {
  for (const width of [1440, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: width < 700 ? 844 : 1000 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await save(page, `${name}-${width}`, width === 390)
  }
  await page.setViewportSize({ width: 1440, height: 1000 })
}

async function addSlot(owner: APIRequestContext, date: string, start = '14:00', end = '15:00') {
  const response = await post(owner, `/owner/facilities/${venue}/slots/`, { starts_at: utcFromLocal(date, start), ends_at: utcFromLocal(date, end) })
  expect(response.status(), await response.text()).toBe(201)
  return await response.json() as { id: string; total_price_kzt: number }
}

test('R2-01 player creates and validates profile, keeps preferences private, then publishes details', async ({ page, request }) => {
  const name = 'QA Community Midfielder ' + randomUUID().slice(0, 6)
  const email = 'qa-profile-' + randomUUID().slice(0, 8) + '@example.test'
  const result = await post(request, '/auth/register/', { email, display_name: name, password: password(), role: 'PLAYER' })
  expect(result.status(), await result.text()).toBe(201)
  await login(page, email)
  await page.getByRole('link', { name: 'My player profile' }).click()
  await expect(page.getByLabel('Display name')).toHaveValue(name)
  await page.getByLabel('Display name').fill('   ')
  await page.getByRole('button', { name: 'Save player profile' }).click()
  await expect(page.getByRole('alert')).toContainText('Check the information you entered.')
  await page.getByLabel('Display name').fill(name)
  await page.getByLabel('City', { exact: true }).selectOption('almaty')
  await page.getByLabel('About you').fill('Synthetic test profile that enjoys football.')
  await page.getByLabel('Football', { exact: true }).check()
  await page.getByLabel('Forward', { exact: true }).check()
  await page.getByLabel('Saturday evening').check()
  await page.getByLabel('Playing level').selectOption('ADVANCED')
  await page.getByLabel('Avatar style').selectOption('violet')
  await page.getByLabel('Publish in the player directory').check()
  await page.getByLabel('Share my bio', { exact: false }).uncheck()
  await save(page, 'profile-editor', true)
  await page.getByRole('button', { name: 'Save player profile' }).click()
  await expect(page.getByRole('status')).toHaveText('Player profile saved.')
  const privateList = await (await request.get('/api/v1/community/players/', { params: { q: name, sport: 'football' } })).json()
  expect(privateList.count).toBe(0)
  await page.getByLabel('Share my bio', { exact: false }).check()
  await page.getByRole('button', { name: 'Save player profile' }).click()
  await expect(page.getByRole('status')).toHaveText('Player profile saved.')
  await page.getByRole('link', { name: 'Players', exact: true }).click()
  await page.getByLabel('Search by name').fill(name)
  await page.getByLabel('Sport', { exact: true }).selectOption('football')
  await page.getByLabel('Availability', { exact: true }).selectOption('5-evening')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByText('1 player', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'View profile for ' + name }).click()
  await expect(page.getByRole('heading', { name })).toBeVisible()
  await expect(page.getByText('Synthetic test profile that enjoys football.')).toBeVisible()
  await expect(page.getByText(email)).toHaveCount(0)
  await save(page, 'player-profile')
})

test('R2-01 captain manages recruitment and recommendations; application, invitation and leave work across sessions', async ({ page, browser }) => {
  await login(page, captainEmail)
  await page.getByRole('link', { name: 'Community', exact: true }).click()
  await page.getByRole('link', { name: 'Teams', exact: true }).click()
  await page.getByRole('link', { name: 'Create a team' }).click()
  const name = 'QA Rovers ' + randomUUID().slice(0, 6)
  await page.getByLabel('Team name').fill(name)
  await page.getByLabel('Description').fill('Synthetic QA team for the captain and roster workflow.')
  await page.getByLabel('City', { exact: true }).selectOption('almaty')
  await page.getByLabel('Sport', { exact: true }).selectOption('football')
  await page.getByLabel('Playing level').selectOption('ADVANCED')
  await page.getByLabel('Forward', { exact: true }).check()
  await page.getByLabel('Saturday evening').check()
  await save(page, 'team-editor', true)
  await page.getByRole('button', { name: 'Create team' }).click()
  await expect(page.getByRole('heading', { name })).toBeVisible()
  const teamPath = new URL(page.url()).pathname
  await page.getByRole('link', { name: 'Edit team' }).click()
  await page.getByLabel('Description').fill('Updated recruitment for Saturday evening.')
  await page.getByRole('button', { name: 'Save team' }).click()
  await expect(page.getByText('Updated recruitment for Saturday evening.')).toBeVisible()
  const daniyar = () => page.getByRole('article').filter({ has: page.getByRole('link', { name: 'Demo Daniyar', exact: true }) })
  await expect(daniyar().getByText(/100\s*\/ 100/)).toBeVisible()
  await expect(daniyar().getByRole('progressbar', { name: 'Availability compatibility' })).toHaveAttribute('value', '25')
  await daniyar().getByText('How this score was calculated').click()
  await expect(daniyar().getByText('Matched 1 of 1 preferred time window.')).toBeVisible()
  await verifyWidths(page, 'team-compatibility')
  await save(page, 'team-compatibility', true)

  const context = await browser.newContext()
  const player = await context.newPage()
  try {
    await login(player, inviteeEmail)
    await player.goto(teamPath + '/edit')
    await expect(player.getByRole('alert')).toContainText('Only this team')
    await player.goto(teamPath)
    await player.getByRole('button', { name: 'Apply to join' }).click()
    await expect(player.getByText('Application sent.')).toBeVisible()
    await player.getByRole('link', { name: 'View my application' }).click()
    await player.getByRole('article').filter({ hasText: name }).getByRole('button', { name: 'Withdraw' }).click()
    await expect(player.getByText('Withdrawn', { exact: true })).toBeVisible()
    await daniyar().getByRole('button', { name: 'Invite to team' }).click()
    await expect(page.getByText('Invitation sent.')).toBeVisible()
    await player.reload()
    const invite = player.getByRole('article').filter({ hasText: name }).filter({ hasText: 'Invitation' })
    await invite.getByRole('button', { name: 'Accept' }).click()
    await expect(invite.getByText('Accepted')).toBeVisible()
    await save(player, 'team-requests')
    await player.goto(teamPath)
    await player.getByRole('button', { name: 'Leave team' }).click()
    await expect(player.getByRole('dialog').getByRole('button', { name: 'Stay on team' })).toBeFocused()
    await player.getByRole('button', { name: 'Confirm leave' }).click()
    await expect(player.getByText('You left the team.')).toBeVisible()
    await player.goto('/community/requests?view=memberships')
    await expect(player.getByRole('article').filter({ hasText: name })).toContainText('Left')
  } finally {
    await context.close()
  }
})

test('R2-03 private split shows equal shares, collects custom shares and refunds once on booking cancellation', async ({ page, browser, request }) => {
  expect((await post(request, '/auth/login/', { email: ownerEmail, password: password() })).status()).toBe(200)
  const day = shiftDay(almatyToday(), 31 + Math.floor(Math.random() * 20))
  const slot = await addSlot(request, day, '15:00', '16:00')
  await login(page, captainEmail)
  const bookingResponse = await post(page.request, '/bookings/', { slot_id: slot.id, expected_total_price_kzt: slot.total_price_kzt })
  expect(bookingResponse.status(), await bookingResponse.text()).toBe(201)
  const booking = await bookingResponse.json() as { id: string; total_price_kzt: number }
  await page.goto('/bookings/' + booking.id)
  await page.getByRole('link', { name: 'Split payment', exact: true }).click()
  await page.getByRole('button', { name: 'Add Demo Daniyar' }).click()
  await expect(page.getByText(money(Math.ceil(booking.total_price_kzt / 2)), { exact: true }).first()).toBeVisible()
  await page.getByLabel('Custom amounts').check()
  await page.getByLabel('Demo Amina share (KZT)').fill('1')
  await page.getByLabel('Demo Daniyar share (KZT)').fill('3321')
  await expect(page.getByRole('button', { name: 'Review and send invitations' })).toBeDisabled()
  await page.getByLabel('Demo Amina share (KZT)').fill(String(booking.total_price_kzt - 3321))
  await page.setViewportSize({ width: 768, height: 1000 })
  const name = page.locator('.split-config-row').getByRole('strong').filter({ hasText: /^Demo Daniyar$/ })
  await expect.poll(() => name.evaluate(element => {
    const text = document.createRange()
    text.selectNodeContents(element)
    return text.getClientRects().length
  })).toBe(1)
  await verifyWidths(page, 'split-config')
  await page.getByRole('button', { name: 'Review and send invitations' }).click()
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Review allocation' })).toBeFocused()
  await save(page, 'split-review-dialog')
  await page.getByRole('dialog').getByRole('button', { name: 'Send invitations', exact: true }).click()
  await expect(page.getByText('Split invitations sent.')).toBeVisible()
  const splitPath = new URL(page.url()).pathname

  const context = await browser.newContext()
  const player = await context.newPage()
  try {
    await login(player, inviteeEmail)
    await player.getByRole('link', { name: 'My booking splits' }).click()
    await player.goto(splitPath)
    await expect(player.getByText('No real money will be charged.', { exact: false })).toBeVisible()
    await player.getByRole('button', { name: 'Accept invitation' }).click()
    await player.getByRole('button', { name: 'Start mock payment' }).click()
    await expect(player.getByRole('button', { name: 'Simulate success' })).toBeVisible()
    await save(player, 'split-mock-payment')
    await player.getByRole('button', { name: 'Simulate failure' }).click()
    await expect(player.getByText('Mock payment failed.', { exact: false })).toBeVisible()
    await player.getByRole('button', { name: 'Start another attempt' }).click()
    await player.getByRole('button', { name: 'Simulate success' }).click()
    await expect(player.getByText('Mock payment recorded.')).toBeVisible()
    await expect(player.getByRole('heading', { name: 'Payment history' })).toBeVisible()
    await page.getByRole('button', { name: 'Refresh payment progress' }).click()
    await expect(page.getByText('Paid', { exact: true }).last()).toBeVisible()
    await save(page, 'split-progress', true)
    const calendarPath = `/api/v1/facilities/${venue}/availability/?date=${day}`
    const state = async () => (await (await request.get(calendarPath)).json()).slots.find((row: { id: string }) => row.id === slot.id).availability
    expect(await state()).toBe('BOOKED')
    await page.getByRole('link', { name: 'View reservation' }).click()
    await page.getByRole('button', { name: 'Cancel reservation' }).click()
    await page.getByRole('button', { name: 'Confirm cancellation' }).click()
    await expect(page.getByText('Reservation cancelled.', { exact: false })).toBeVisible()
    expect(await state()).toBe('AVAILABLE')
    await player.getByRole('button', { name: 'Refresh payment progress' }).click()
    await expect(player.getByText('Booking cancelled. Paid mock shares were refunded.')).toBeVisible()
    await expect(player.getByRole('listitem').filter({ hasText: 'Refund' })).toHaveCount(1)
    await player.getByRole('button', { name: 'Switch to dark theme' }).click()
    await save(player, 'split-refunded-dark')
    await axe(player)
  } finally {
    await context.close()
  }
})

test('R2-04 owner configures a tariff and checkout requires explicit confirmation of the updated quote', async ({ page, browser }) => {
  await login(page, ownerEmail)
  const date = shiftDay(almatyToday(), 64 + Math.floor(Math.random() * 20))
  const slot = await addSlot(page.request, date, '16:00', '17:00')
  const context = await browser.newContext()
  const player = await context.newPage()
  try {
    await login(player, inviteeEmail)
    await player.goto(`/facilities/${venue}/reserve?date=${date}&slot=${slot.id}`)
    await expect(player.getByRole('button', { name: 'Confirm reservation', exact: true })).toBeVisible()
    await page.goto('/owner/pricing?venue=' + venue)
    await expect(page.getByRole('heading', { name: 'Weekly rate schedule' })).toBeVisible()
    await page.getByRole('button', { name: 'New pricing rule' }).click()
    const name = 'QA peak ' + randomUUID().slice(0, 6)
    const weekday = (new Date(date + 'T12:00:00Z').getUTCDay() + 6) % 7
    await page.getByLabel('Rule name').fill(name)
    await page.getByLabel('Day of week').selectOption(String(weekday))
    await page.getByLabel('Hourly rate (KZT)', { exact: true }).fill('17777')
    await page.getByLabel('Start time').fill('16:00')
    await page.getByLabel('End time', { exact: true }).fill('18:00')
    await page.getByLabel('Starts on (optional)').fill(date)
    await page.getByLabel('Ends on (optional)').fill(date)
    await save(page, 'pricing-editor', true)
    await page.getByRole('button', { name: 'Save pricing rule' }).click()
    await expect(page.getByText('Pricing rule saved.')).toBeVisible()
    await page.getByLabel('Preview date').fill(date)
    await page.getByLabel('Preview time').fill('16:00')
    await page.getByRole('button', { name: 'Preview rate' }).click()
    await expect(page.getByRole('status').filter({ hasText: name })).toContainText('17,777 ₸')
    await player.getByRole('button', { name: 'Confirm reservation', exact: true }).click()
    await expect(player.getByRole('alert')).toContainText('The price changed.')
    await expect(player.getByText('Previous quote ' + money(slot.total_price_kzt))).toBeVisible()
    await save(player, 'quote-changed')
    await player.getByRole('button', { name: 'Confirm updated price' }).click()
    await expect(player.getByRole('heading', { name: 'Reservation confirmed' })).toBeVisible()
    await expect(player.getByText('17,777 ₸', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: new RegExp(name) }).click()
    await page.getByLabel('Rule enabled').uncheck()
    await page.getByRole('button', { name: 'Save pricing rule' }).click()
    await expect(page.getByRole('button', { name: new RegExp(name) })).toContainText('Disabled')
    await player.reload()
    await expect(player.getByText('17,777 ₸', { exact: true })).toBeVisible()
  } finally {
    await context.close()
  }
})

test('Sprint 5 responsive Community and Pricing screens render and pass accessibility checks', async ({ page }) => {
  test.setTimeout(90_000)
  await page.goto('/community/players')
  await expect(page.getByRole('link', { name: 'View profile for Demo Daniyar' })).toBeVisible()
  await verifyWidths(page, 'community')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await save(page, 'community-dark')
  await axe(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await save(page, 'community-dark-390', true)
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.getByRole('link', { name: 'Teams', exact: true }).click()
  await expect(page.getByRole('link', { name: 'View team Demo City Rovers' })).toBeVisible()
  await save(page, 'teams-dark')
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await login(page, ownerEmail)
  const owned = await (await page.request.get('/api/v1/owner/facilities/')).json() as { id: string }[]
  let demoVenue: string | null = null
  for (const item of owned) {
    const response = await page.request.get(`/api/v1/owner/facilities/${item.id}/pricing/`)
    const { rules } = await response.json() as { rules: { label: string; effective_from: string }[] }
    if (rules.some(rule => rule.label === 'Demo evening peak')) {
      demoVenue = item.id
      break
    }
  }
  expect(demoVenue).toBeTruthy()
  await page.goto('/owner/pricing?venue=' + demoVenue)
  await expect(page.getByRole('button', { name: /Demo evening peak/ })).toBeVisible()
  await verifyWidths(page, 'pricing')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await save(page, 'pricing-dark', true)
  await axe(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await save(page, 'pricing-dark-390', true)
})
