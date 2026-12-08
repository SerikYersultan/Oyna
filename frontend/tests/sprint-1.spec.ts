import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { randomUUID } from 'node:crypto'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

function demoPassword() {
  const password = process.env.OYNA_DEMO_PASSWORD
  if (!password) throw new Error('Load OYNA_DEMO_PASSWORD from the local .env before running browser tests.')
  return password
}

function fixtureEmail() {
  return `qa-${randomUUID()}@demo.example.test`
}

async function signIn(page: Page, email: string, password: string) {
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

async function axe(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(results.violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((node) => node.target) }))).toEqual([])
}

async function screenshot(page: Page, filename: string, fullPage = false) {
  if (process.env.OYNA_QA_SCREENSHOTS !== '1') return
  const directory = resolve('../docs/sprint-1')
  await mkdir(directory, { recursive: true })
  await page.evaluate(async () => {
    await document.fonts.ready
    window.scrollTo(0, 0)
  })
  await page.screenshot({ path: resolve(directory, filename + '.png'), fullPage, animations: 'disabled' })
}

test('US-02 homepage and catalog load real PostgreSQL sample venues', async ({ page, request }) => {
  const health = await request.get('/api/v1/health/')
  expect(await health.json()).toEqual({ status: 'ok' })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Find your pitch/ })).toBeVisible()
  await expect(page.getByRole('article')).toHaveCount(3)
  await expect(page.getByText('Arena 01')).toBeVisible()
  await page.getByRole('main').getByRole('link', { name: 'Find a venue' }).click()
  await expect(page).toHaveURL('/facilities')
  await expect(page.getByText('20 venues')).toBeVisible()
  await expect(page.getByRole('article')).toHaveCount(20)
  await expect(page.getByText('Sample venue', { exact: true })).toHaveCount(20)
  await expect(page.getByText('12,000 ₸', { exact: false }).first()).toBeVisible()
  const photos = await page.locator('.venue-card img').all()
  for (const photo of photos) {
    await photo.scrollIntoViewIfNeeded()
    await expect.poll(() => photo.evaluate(image => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  }
  await screenshot(page, 'catalog-light')
})

test('US-01 player registration, validation, duplicate email, login, refresh and logout', async ({ page, context }) => {
  const email = fixtureEmail()
  const password = 'Sprint1-QA!Distant-9486'
  await page.goto('/register')
  await page.getByLabel('Display name').fill('Sprint 1 Demo Player')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill('123456789012')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('aria-invalid', 'true')
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('Account created. Sign in to continue.')).toBeVisible()
  await expect(page.getByLabel('Email address')).toHaveValue(email)
  expect((await context.cookies()).some(({ name }) => name === 'sessionid')).toBe(false)

  await signIn(page, email, 'Wrong-Password-Example')
  await expect(page.getByRole('alert')).toContainText('The email or password is incorrect.')
  await signIn(page, email.toUpperCase(), password)
  await expect(page.getByRole('heading', { name: 'My account' })).toBeVisible()
  await expect(page.getByText(email)).toBeVisible()
  expect((await context.cookies()).find(({ name }) => name === 'sessionid')?.httpOnly).toBe(true)

  await page.reload()
  await expect(page.getByText(email)).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL('/login')
  expect((await context.cookies()).some(({ name }) => name === 'sessionid')).toBe(false)
  await page.goto('/profile')
  await expect(page).toHaveURL('/login')

  await page.goto('/register')
  await page.getByLabel('Display name').fill('Duplicate Demo Player')
  await page.getByLabel('Email address').fill(email.toUpperCase())
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('alert')).toContainText('An account with this email already exists.')
  await expect(page.getByLabel('Email address')).toHaveAttribute('aria-invalid', 'true')
})

test('US-01 owner signup shows server-issued pending status', async ({ page }) => {
  const email = fixtureEmail()
  const password = 'Sprint1-QA!Distant-9486'
  await page.goto('/')
  await page.getByRole('link', { name: 'Create owner account' }).click()
  await expect(page.getByLabel('Account type')).toHaveValue('OWNER')
  await page.getByLabel('Display name').fill('Sprint 1 Demo Owner')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL('/login')
  await signIn(page, email, password)
  await expect(page.getByRole('navigation').getByText('Owner account')).toBeVisible()
  await expect(page.getByText('Pending approval')).toBeVisible()
})

for (const { role, email } of [
  { role: 'Owner', email: 'owner@demo.example.test' },
  { role: 'Admin', email: 'admin@demo.example.test' },
]) {
  test(`US-01 seeded ${role} has a role-aware account and can sign out`, async ({ page }) => {
    await page.goto('/login')
    await signIn(page, email, demoPassword())
    await expect(page.getByRole('heading', { name: 'Account overview' })).toBeVisible()
    await expect(page.getByRole('navigation').getByText(`${role} account`)).toBeVisible()
    await expect(page.getByText(email)).toBeVisible()
    if (role === 'Owner') {
      await expect(page.getByText('Approved', { exact: true })).toBeVisible()
      await screenshot(page, 'owner-desktop')
    }
    await axe(page)
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page).toHaveURL('/login')
  })
}

test('US-02 handles loading, network failure, retry and empty catalog', async ({ page }) => {
  let unblock: () => void = () => {}
  const delayed = new Promise<void>((done) => { unblock = done })
  await page.route('**/api/v1/facilities/?*', async (route) => {
    await delayed
    await route.abort()
  })
  await page.goto('/facilities')
  await expect(page.getByText('Loading venues…')).toBeAttached()
  unblock()
  await expect(page.getByRole('alert')).toContainText('Could not load venues')
  await page.unroute('**/api/v1/facilities/?*')
  await page.route('**/api/v1/facilities/?*', (route) => route.fulfill({
    json: { count: 0, results: [], next: null, previous: null },
  }))
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByText('No venues to show')).toBeVisible()
})

test('US-02 bad pagination has a route back to the first page', async ({ page }) => {
  await page.goto('/facilities?page=2')
  await expect(page.getByRole('alert')).toContainText('Could not load venues')
  await page.getByRole('link', { name: 'First page' }).click()
  await expect(page.getByRole('article')).toHaveCount(20)
})

test('Keyboard, themes and responsive layouts at 390, 768, 1024 and 1440 px', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
  await page.goto('/')
  await expect(page.getByRole('article')).toHaveCount(3)
  for (const width of [390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1050 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await screenshot(page, `home-${width}`, width === 390)
    await axe(page)
  }
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.goto('/facilities')
  await expect(page.getByText('20 venues')).toBeVisible()
  await screenshot(page, 'catalog-dark')
  await axe(page)

  await page.goto('/login')
  await expect(page.getByLabel('Password', { exact: true })).toBeEnabled()
  await screenshot(page, 'login-dark')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  await page.getByRole('link', { name: 'Create an account' }).click()
  await expect(page.getByLabel('Account type')).toBeVisible()
  await screenshot(page, 'register-desktop')
  await axe(page)
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await screenshot(page, 'register-mobile')
  await axe(page)
  expect(errors).toEqual([])
})
