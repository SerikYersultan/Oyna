import { randomUUID } from 'node:crypto'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { almatyToday, shiftDay, utcFromLocal } from '../src/shared/almaty'

const arena = '20000000-0000-4000-8000-000000000001'
const urban = '20000000-0000-4000-8000-000000000002'
const future = (days: number) => shiftDay(almatyToday(), days)
function password() {
  if (!process.env.OYNA_DEMO_PASSWORD) throw new Error('Load the demo password from the ignored .env.')
  return process.env.OYNA_DEMO_PASSWORD
}

async function login(page: Page, loginName: string, open = true) {
  if (open) await page.goto('/login')
  await page.getByLabel('Email address').fill(`${loginName}@demo.example.test`)
  await page.getByLabel('Password', { exact: true }).fill(password())
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}
async function post(context: APIRequestContext, path: string, data: object) {
  const { csrfToken } = await (await context.get('/api/v1/auth/csrf/')).json()
  return context.post('/api/v1' + path, {
    data, headers: { 'X-CSRFToken': csrfToken, 'Idempotency-Key': randomUUID() },
  })
}
async function save(page: Page, name: string, fullPage = false) {
  if (process.env.OYNA_SPRINT_4_SCREENSHOTS !== '1') return
  const folder = resolve('../docs/sprint-4')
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
async function publishViaAPI(context: APIRequestContext, date: string) {
  expect((await post(context, '/auth/login/', { email: 'owner@demo.example.test', password: password() })).status()).toBe(200)
  const { slots } = await (await context.get(`/api/v1/facilities/${arena}/availability/?date=${date}`)).json() as {
    slots: { id: string; bookable: boolean; duration_minutes: number }[]
  }
  const slot = slots.find(slot => slot.bookable && slot.duration_minutes === 60)
  expect(slot).toBeTruthy()
  const response = await post(context, '/owner/matches/', {
    slot_id: slot!.id, title: 'Demo · Evening five-a-side', cutoff_at: utcFromLocal(date, '09:30'), total_price_kzt: 10000,
  })
  expect(response.status()).toBe(201)
  return response.json()
}

test('US-10 owner publishes, US-11 player sees the hold, fails payment, rejoins and withdraws', async ({ page, browser }) => {
  await login(page, 'owner')
  await expect(page).toHaveURL('/profile')
  await page.goto('/owner/matches')
  const title = `Demo Cup ${randomUUID().slice(0, 6)}`
  const date = future(2)
  await page.getByLabel('Match title (optional)').fill(title)
  await page.getByLabel('Facility', { exact: true }).selectOption(urban)
  await page.getByLabel('Kickoff date').fill(date)
  await page.getByLabel('Available slot').selectOption({ label: '10:00–11:00' })
  await page.getByLabel('Cutoff time').fill('09:30')
  await save(page, 'owner-publication')
  await page.getByRole('button', { name: 'Publish match' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Match published.' })).toBeVisible()
  await expect(page.getByRole('link', { name: title, exact: true })).toBeVisible()
  await save(page, 'owner-matches', true)
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await save(page, 'owner-matches-390', true)

  const context = await browser.newContext()
  const player = await context.newPage()
  try {
    await player.goto(`/facilities/${urban}?date=${date}`)
    await expect(player.getByRole('button', { name: /10:00.*Match hold/ })).toBeDisabled()
    await player.getByRole('link', { name: new RegExp(title) }).click()
    await expect(player.getByText('0/10 paid', { exact: true })).toBeVisible()
    await player.getByRole('link', { name: 'Sign in to join' }).click()
    await login(player, 'player', false)
    await expect(player.getByRole('heading', { name: title })).toBeVisible()
    await player.getByRole('button', { name: 'Join open match' }).click()
    await player.getByRole('link', { name: 'Continue to mock payment' }).click()
    await expect(player.getByText('No real money will be charged')).toBeVisible()
    await expect(player.getByRole('button', { name: 'Simulate success' })).toBeVisible()
    await save(player, 'mock-checkout')
    await axe(player)
    await player.getByRole('button', { name: 'Switch to dark theme' }).click()
    await expect(player.locator('html')).toHaveAttribute('data-theme', 'dark')
    await save(player, 'mock-checkout-dark')
    await axe(player)
    await player.getByRole('button', { name: 'Switch to light theme' }).click()
    await player.getByRole('button', { name: 'Simulate failure' }).click()
    await expect(player.getByText('The payment failed and your place is released.')).toBeVisible()
    await player.getByRole('link', { name: 'Return to match' }).click()
    await player.getByRole('button', { name: 'Join open match' }).click()
    await player.getByRole('link', { name: 'Continue to mock payment' }).click()
    await player.getByRole('button', { name: 'Simulate success' }).click()
    await expect(player.getByRole('status').filter({ hasText: 'Successful' })).toBeVisible()
    await player.getByRole('link', { name: 'Return to match' }).click()
    await expect(player.getByText('1/10 paid', { exact: true })).toBeVisible()
    await save(player, 'match-one-paid')
    await player.getByRole('button', { name: 'Leave match' }).click()
    const dialog = player.getByRole('dialog', { name: 'Leave this match?' })
    await expect(dialog.getByRole('button', { name: 'Keep my place' })).toBeFocused()
    await save(player, 'leave-dialog')
    await dialog.getByRole('button', { name: 'Confirm leave' }).click()
    await expect(player.getByText('Mock payment · Refunded')).toBeVisible()
    await player.goto('/participations')
    await expect(player.getByRole('article').filter({ hasText: title })).toHaveCount(2)
    await save(player, 'participation-history')
  } finally {
    await context.close()
  }
})

test('US-12 seeded match-player can see group booking and expired refund', async ({ page }) => {
  await login(page, 'match-player-01')
  await expect(page).toHaveURL('/profile')
  await page.goto('/participations')
  const complete = page.getByRole('article').filter({ hasText: 'Ten-player kickoff' }).first()
  const incomplete = page.getByRole('article').filter({ hasText: 'Incomplete match' }).first()
  await expect(complete).toContainText('Confirmed')
  await expect(incomplete).toContainText('Refunded')
  await complete.getByRole('link', { name: 'Match details' }).click()
  await expect(page.getByText('10/10 paid', { exact: true })).toBeVisible()
  await save(page, 'confirmed-match')
  await page.getByRole('link', { name: 'View group booking' }).click()
  await expect(page.getByText('Individual cancellation is unavailable', { exact: false })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancel reservation', exact: true })).toHaveCount(0)
  await save(page, 'group-booking')
  await page.goto('/bookings')
  await expect(page.getByRole('article').filter({ hasText: 'Group booking' }).first()).toBeVisible()
  await page.goto('/participations')
  await incomplete.getByRole('link', { name: 'Match details' }).click()
  await expect(page.getByText('The match expired before all ten players paid.', { exact: false })).toBeVisible()
  await save(page, 'expired-match')
})

test('Sprint 4 discovery and match detail render at four widths and in dark mode', async ({ page, playwright, baseURL }) => {
  const owner = await playwright.request.newContext({ baseURL })
  const date = future(3)
  const errors: string[] = []
  page.on('pageerror', err => errors.push(err.message))
  try {
    const match = await publishViaAPI(owner, date)
    for (const width of [390, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1050 })
      await page.goto('/matches')
      await page.getByLabel('City', { exact: true }).selectOption('almaty')
      await page.getByLabel('Match date (Almaty)').fill(date)
      await page.getByRole('button', { name: 'Apply filters' }).click()
      await expect(page.getByRole('article').first()).toBeVisible()
      await expect(page).toHaveURL(new RegExp(`date=${date}`))
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      if (width === 390 || width === 1440) await save(page, `discovery-${width}`, width === 390)
      await axe(page)
      await page.goto(`/matches/${match.id}`)
      await expect(page.getByRole('heading', { name: match.title })).toBeVisible()
      await expect(page.getByRole('img', { name: '0 paid, 0 held, capacity 10' })).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      await save(page, `match-${width}`, width === 390)
      await axe(page)
    }
    await page.getByRole('button', { name: 'Switch to dark theme' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
    await save(page, 'match-dark')
    await axe(page)
    expect(errors).toEqual([])
  } finally {
    await owner.dispose()
  }
})
