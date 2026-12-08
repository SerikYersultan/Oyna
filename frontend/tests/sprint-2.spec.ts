import { randomUUID } from 'node:crypto'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { almatyToday, shiftDay } from '../src/shared/almaty'

const arena = '20000000-0000-4000-8000-000000000001'
const tomorrow = () => shiftDay(almatyToday(), 1)

function password() {
  if (!process.env.OYNA_DEMO_PASSWORD) throw new Error('Load the demo password from .env before starting browser QA.')
  return process.env.OYNA_DEMO_PASSWORD
}

async function signIn(page: Page, email: string, secret = password()) {
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(secret)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL('/profile')
}

async function checkLayout(page: Page, width: number) {
  await page.setViewportSize({ width, height: width === 390 ? 844 : 1050 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
}

async function screenshot(page: Page, filename: string, fullPage = false) {
  if (process.env.OYNA_SPRINT_2_SCREENSHOTS !== '1') return
  const directory = resolve('../docs/sprint-2')
  await mkdir(directory, { recursive: true })
  await page.evaluate(async () => {
    await document.fonts.ready
    window.scrollTo(0, 0)
    await new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))
  })
  await page.screenshot({ path: resolve(directory, filename + '.png'), fullPage, animations: 'disabled' })
}

async function checkAxe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(results.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map(node => node.target) }))).toEqual([])
}

test('US-03 catalog filters by city, sport, price, date and availability and keeps URL state', async ({ page }) => {
  await page.goto('/facilities')
  await expect(page.getByText('20 venues')).toBeVisible()
  await page.getByLabel('Search venue').fill('medeU')
  await page.getByLabel('City', { exact: true }).selectOption('almaty')
  await page.getByLabel('Sport', { exact: true }).selectOption('football')
  await page.getByLabel('Min hourly price (₸)').fill('8000')
  await page.getByLabel('Max hourly price (₸)').fill('8000')
  await page.getByLabel('Date (Almaty)').fill(tomorrow())
  await page.getByLabel('Availability', { exact: true }).selectOption('true')
  await page.getByLabel('Sort by').selectOption('price_asc')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('article')).toHaveCount(1)
  await expect(page.getByRole('heading', { name: 'Urban Pitch' })).toBeVisible()
  const search = new URL(page.url()).searchParams
  expect(Object.fromEntries(search)).toEqual({
    q: 'medeU', city: 'almaty', sport: 'football', min_price_kzt: '8000',
    max_price_kzt: '8000', date: tomorrow(), available: 'true', sort: 'price_asc',
  })
  await page.reload()
  await expect(page.getByLabel('Availability', { exact: true })).toHaveValue('true')
  await expect(page.getByRole('article')).toHaveCount(1)
  await page.getByLabel('Search venue').fill('no venue has this label')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByText('No venues match these filters.', { exact: false })).toBeVisible()
  await page.getByRole('link', { name: 'Reset filters' }).click()
  await expect(page).toHaveURL('/facilities')
  await expect(page.getByLabel('Search venue')).toHaveValue('')
  await expect(page.getByRole('article')).toHaveCount(20)
  await page.getByLabel('Sort by').selectOption('price_desc')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByRole('article').first()).toContainText('12,000 ₸')
})

test('US-04 and US-05 browse real gallery, the Almaty calendar and missing-venue state', async ({ page }) => {
  await page.goto(`/facilities?q=Arena+01&date=${tomorrow()}`)
  await page.getByRole('link', { name: 'View pitch: Arena 01' }).click()
  await expect(page).toHaveURL(`/facilities/${arena}?date=${tomorrow()}`)
  await expect(page.getByRole('heading', { name: 'Arena 01' })).toBeVisible()
  await expect(page.getByText('Changing rooms')).toBeVisible()
  await expect(page.getByText('Illustrative location for a fictional venue')).toBeVisible()
  await page.getByRole('button', { name: /Show image 2/ }).click()
  await expect(page.getByRole('img', { name: 'Illustrated alternate pitch view' })).toBeVisible()
  await expect(page.getByRole('button', { name: /12:00.*Blocked/ })).toBeDisabled()
  await page.getByRole('button', { name: /10:00.*Available/ }).click()
  await expect(page.getByText('60 minutes selected.', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Next day' }).click()
  await expect(page).toHaveURL(`/facilities/${arena}?date=${shiftDay(tomorrow(), 1)}`)
  await expect(page.getByText('60 minutes selected.', { exact: false })).toHaveCount(0)
  await page.getByLabel('Jump to date').fill(shiftDay(tomorrow(), 24))
  await expect(page.getByText('No published times', { exact: false })).toBeVisible()
  await page.goto('/facilities/00000000-0000-4000-8000-000000000000')
  await expect(page.getByRole('heading', { name: 'Venue not found' })).toBeVisible()
})

test('US-09 pending owner creates a facility, admin reviews in order, owner publishes and manages slots', async ({ page, browser }) => {
  const marker = randomUUID().slice(0, 8)
  const owner = `QA Owner ${marker}`
  const venue = `QA Venue ${marker}`
  const email = `sprint2-${marker}@demo.example.test`
  const secret = 'S2-Fictional!Fixture-49261'
  await page.goto('/register?role=owner')
  await page.getByLabel('Display name').fill(owner)
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(secret)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL('/login')
  await signIn(page, email, secret)
  await page.getByRole('link', { name: 'Open Oyna Business' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await page.getByRole('button', { name: 'New facility' }).click()
  await page.getByLabel('Venue name').fill(venue)
  await page.getByLabel('Address').fill('Fictional browser QA address')
  await page.getByLabel('Hourly price (₸)').fill('7500')
  await page.getByRole('button', { name: 'Save facility' }).click()
  await expect(page.getByText('Facility draft created for review.')).toBeVisible()
  await page.getByRole('link', { name: `Schedule for ${venue}` }).click()
  await expect(page.getByText('An approved owner and an active, approved facility', { exact: false })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add slot' })).toHaveCount(0)
  const venueId = new URL(page.url()).searchParams.get('facility')

  const admin = await browser.newPage()
  try {
    await signIn(admin, 'admin@demo.example.test')
    await admin.getByRole('link', { name: 'Open review queues' }).click()
    await admin.getByRole('button', { name: `Review ${owner}`, exact: true }).click()
    await admin.getByRole('button', { name: 'Confirm decision' }).click()
    await expect(admin.getByText('Verification decision saved.')).toBeVisible()
    await admin.getByRole('navigation', { name: 'Admin workspace' }).getByRole('link', { name: 'Facilities' }).click()
    await admin.getByRole('button', { name: `Review ${venue}`, exact: true }).click()
    await admin.getByRole('button', { name: 'Confirm decision' }).click()
    await expect(admin.getByText('Verification decision saved.')).toBeVisible()
  } finally {
    await admin.close()
  }
  await page.reload()
  await expect(page.getByRole('button', { name: 'Add slot' })).toBeVisible()
  await page.getByLabel('Jump to date').fill(tomorrow())
  await page.getByRole('button', { name: 'Add slot' }).click()
  await page.getByLabel('Start time').fill('10:00')
  await page.getByLabel('End time').fill('11:00')
  await page.getByRole('button', { name: 'Save slot' }).click()
  await expect(page.getByText('Slot published.')).toBeVisible()
  await expect(page.getByRole('row', { name: /10:00.*Available/ })).toBeVisible()
  await page.getByRole('button', { name: 'Add slot' }).click()
  await page.getByLabel('Start time').fill('10:30')
  await page.getByLabel('End time').fill('11:30')
  await page.getByRole('button', { name: 'Save slot' }).click()
  await expect(page.getByRole('alert')).toContainText('overlaps an existing slot')
  await page.getByRole('button', { name: 'Cancel' }).click()

  await page.getByRole('button', { name: 'Block time' }).click()
  await page.getByLabel('Start time').fill('10:00')
  await page.getByLabel('End time').fill('11:00')
  await page.getByLabel('Block reason (optional)').fill('Offline maintenance')
  await page.getByRole('button', { name: 'Save block' }).click()
  await expect(page.getByRole('row', { name: /10:00.*Blocked/ })).toBeVisible()
  await page.getByRole('button', { name: 'Release block' }).click()
  await expect(page.getByRole('row', { name: /10:00.*Available/ })).toBeVisible()
  await page.getByRole('button', { name: 'Edit slot 10:00' }).click()
  await page.getByLabel('Published', { exact: true }).uncheck()
  await page.getByRole('button', { name: 'Save slot' }).click()
  await expect(page.getByRole('row', { name: /10:00.*Withdrawn/ })).toBeVisible()

  const publicVenue = await page.request.get(`/api/v1/facilities/${venueId}/`)
  expect(publicVenue.status()).toBe(200)
  const foreign = await page.request.get(`/api/v1/owner/facilities/${arena}/schedule/?date=${tomorrow()}`)
  expect(foreign.status()).toBe(404)

  await page.getByRole('navigation', { name: 'Business workspace' }).getByRole('link', { name: 'Facilities' }).click()
  await page.getByRole('button', { name: `Edit ${venue}` }).click()
  await page.getByLabel('Description').fill('Updated fictional browser QA facility')
  await page.getByRole('button', { name: 'Save facility' }).click()
  await expect(page.getByText('Facility details saved.')).toBeVisible()
  expect((await page.request.get(`/api/v1/facilities/${venueId}/`)).status()).toBe(404)
})

test('Player and guest routes enforce workspace role', async ({ page }) => {
  await page.goto('/owner/calendar')
  await expect(page).toHaveURL('/login')
  await signIn(page, 'player@demo.example.test')
  await page.goto('/admin/owners')
  await expect(page.getByRole('heading', { name: 'Access restricted' })).toBeVisible()
  await page.goto('/owner')
  await expect(page.getByRole('heading', { name: 'Access restricted' })).toBeVisible()
})

test('Sprint 2 public visual and accessibility checks at 390, 768, 1024 and 1440 px', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  for (const width of [1440, 1024, 768, 390]) {
    await checkLayout(page, width)
    await page.goto('/facilities')
    await expect(page.getByRole('article')).toHaveCount(20)
    await checkLayout(page, width)
    if (width === 1440 || width === 390) await screenshot(page, `catalog-${width}`)
    await checkAxe(page)
    await page.goto(`/facilities/${arena}?date=${tomorrow()}`)
    await expect(page.getByRole('button', { name: /10:00.*Available/ })).toBeVisible()
    await checkLayout(page, width)
    await screenshot(page, `detail-${width}`, width === 390 || width === 1440)
    await checkAxe(page)
  }
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await checkLayout(page, 1440)
  await screenshot(page, 'detail-dark')
  await checkAxe(page)
  expect(errors).toEqual([])
})

test('Sprint 2 verifies Business schedule and admin layouts in both themes', async ({ page }) => {
  await signIn(page, 'owner@demo.example.test')
  await page.goto('/owner')
  await expect(page.getByRole('heading', { name: 'Your facilities' })).toBeVisible()
  await expect(page.getByText('Total facilities')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Edit Arena 01', exact: true })).toBeVisible()
  await screenshot(page, 'owner-overview')
  await checkAxe(page)
  await page.goto(`/owner/calendar?facility=${arena}&date=${tomorrow()}`)
  await expect(page.getByRole('row', { name: /12:00.*Blocked/ })).toBeVisible()
  for (const width of [1440, 1024, 768, 390]) {
    await checkLayout(page, width)
    await screenshot(page, `owner-calendar-${width}`, width === 390)
    await checkAxe(page)
  }
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await checkLayout(page, 1440)
  await screenshot(page, 'owner-calendar-dark')
  await checkAxe(page)
  await page.goto('/profile')
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL('/login')
  await signIn(page, 'admin@demo.example.test')
  await page.goto('/admin/facilities?status=APPROVED')
  await expect(page.getByRole('heading', { name: 'Facility verification' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Review Arena 01', exact: true })).toBeVisible()
  await screenshot(page, 'admin-facilities-dark')
  await checkAxe(page)
})
