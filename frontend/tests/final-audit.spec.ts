import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { almatyToday, shiftDay } from '../src/shared/almaty'

const widths = [390, 768, 1024, 1440]
const padel = 'Demo Astana Padel'
const catalog = '/facilities?sport=padel&city=astana'
const output = resolve('../docs/final-audit')

async function ready(page: Page, selector: string) {
  await expect(page.locator(selector).first()).toBeVisible()
  await expect(page.locator('.skeleton:visible,.booking-skeleton:visible')).toHaveCount(0)
}

async function screenshot(page: Page, name: string) {
  if (process.env.OYNA_FINAL_SCREENSHOTS !== '1') return
  await mkdir(output, { recursive: true })
  await page.evaluate(async () => {
    window.scrollTo(0, 0)
    await document.fonts.ready
    const images = [...document.images].filter(image => {
      const bounds = image.getBoundingClientRect()
      return bounds.top < innerHeight && bounds.bottom > 0
    })
    await Promise.all(images.map(image => image.decode()))
  })
  await page.screenshot({ path: resolve(output, `${name}.png`), animations: 'disabled' })
}

async function axe(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  expect(result.violations.map(item => [item.id, item.nodes.map(node => node.target)])).toEqual([])
}

async function responsive(page: Page, name: string) {
  for (const width of widths) {
    await page.setViewportSize({ width, height: width < 700 ? 844 : 1050 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await screenshot(page, `${name}-${width}`)
  }
}

async function language(page: Page, value: 'en' | 'ru' | 'kk') {
  await page.locator('.language-select').selectOption(value)
  await expect(page.locator('html')).toHaveAttribute('lang', value)
}

async function signIn(page: Page, email: string) {
  const password = process.env.OYNA_DEMO_PASSWORD
  if (!password) throw new Error('Load the isolated QA demo password before running Playwright.')
  await page.goto('/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page).toHaveURL('/profile')
}

test('final mobile catalog keeps venue results visible and filters accessible by keyboard', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/facilities')
  await ready(page, '.venue-card')
  await expect(page.getByRole('heading', { name: 'Sports venues', exact: true })).toBeVisible()
  const filters = page.getByRole('button', { name: /Advanced filters/ })
  await expect(filters).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByLabel('City', { exact: true })).toBeHidden()
  await filters.focus()
  await page.keyboard.press('Enter')
  await expect(filters).toHaveAttribute('aria-expanded', 'true')
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('City', { exact: true })).toBeFocused()
  await page.getByLabel('City', { exact: true }).selectOption('astana')
  await page.getByLabel('Sport', { exact: true }).selectOption('padel')
  await screenshot(page, 'catalog-filter-panel-390')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page).toHaveURL('/facilities?city=astana&sport=padel')
  await expect(filters).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByRole('region', { name: 'Venue results' })).toBeFocused()
  await expect(page.getByRole('heading', { name: padel })).toBeVisible()
  await expect(page.locator('.venue-image img')).toHaveJSProperty('naturalWidth', 640)
  expect(await page.locator('.venue-image img').getAttribute('src')).toBe('/art/court-padel.webp')
  await axe(page)
  await responsive(page, 'catalog')
})

test('final public routes render in three languages and preserve fixture names', async ({ page }) => {
  test.setTimeout(75_000)
  const reply = await page.request.get('/api/v1' + catalog)
  const facilityId = (await reply.json()).results[0].id as string
  const matchId = (await (await page.request.get('/api/v1/matches/')).json()).results[0].id as string
  const routes = [
    ['/', '.hero h1', 'Find your pitch', 'Найдите свою площадку', 'Өз алаңыңызды табыңыз'],
    [catalog, '.venue-card', 'Sports venues', 'Спортивные площадки', 'Спорт алаңдары'],
    [`/facilities/${facilityId}`, '.gallery-main img', 'Venue details', 'Данные площадки', 'Алаң деректері'],
    [`/facilities/${facilityId}/reviews`, '.review-card', 'Facility reviews', 'Отзывы о площадке', 'Алаң туралы пікірлер'],
    ['/matches', '.match-card', 'Open matches', 'Открытые матчи', 'Ашық матчтар'],
    ['/community/players', '.community-grid article', 'Find players', 'Найти игроков', 'Ойыншыларды табу'],
    ['/community/teams', '.community-grid article', 'Find teams', 'Найти команды', 'Командаларды табу'],
    ['/login', 'main h1', 'Sign in', 'Войти', 'Кіру'],
    ['/register', 'main h1', 'Create your account', 'Создайте аккаунт', 'Тіркеліңіз'],
  ] as const
  for (const [locale, column] of [['en', 2], ['ru', 3], ['kk', 4]] as const) {
    await page.goto('/')
    await language(page, locale)
    for (const route of routes) {
      await page.goto(route[0])
      await ready(page, route[1])
      await expect(page).toHaveTitle(`${route[column]} | Oyna`)
      if (route[0] === catalog) await expect(page.getByRole('heading', { name: padel })).toBeVisible()
    }
  }
  await page.goto(catalog)
  await page.getByRole('button', { name: /Тақырып.*күңгірт/ }).click()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(page.locator('html')).toHaveAttribute('lang', 'kk')
  await ready(page, '.venue-card')
  await axe(page)
  await screenshot(page, 'catalog-kazakh-dark')
  await page.goto(`/facilities/${facilityId}/reviews`)
  await ready(page, '.review-card')
  await screenshot(page, 'reviews-kazakh-dark')
  await language(page, 'en')
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  for (const [path, selector, name] of [
    ['/', '.venue-card', 'home'],
    [`/facilities/${facilityId}?date=${shiftDay(almatyToday(), 1)}`, '.slot-choice', 'venue'],
    ['/matches', '.match-card', 'matches'],
    [`/matches/${matchId}`, '.match-pitch', 'match-details'],
    ['/community/teams', '.community-grid article', 'community'],
    ['/login', 'main h1', 'login'],
  ]) {
    await page.goto(path)
    await ready(page, selector)
    await screenshot(page, name)
  }
})

test('final owner, player and admin workspaces remain usable across widths and themes', async ({ page, browser }) => {
  test.setTimeout(75_000)
  await signIn(page, 'owner@demo.example.test')
  const venue = (await (await page.request.get('/api/v1' + catalog)).json()).results[0].id as string
  await page.goto('/owner/analytics')
  await ready(page, '.heatmap-table')
  await expect(page.getByText(/Historical occupancy uses retained schedules/)).toBeVisible()
  await responsive(page, 'owner-analytics')
  await axe(page)
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await screenshot(page, 'owner-analytics-dark')
  if (process.env.OYNA_FINAL_SCREENSHOTS === '1') {
    await page.locator('.heatmap-table').scrollIntoViewIfNeeded()
    await page.screenshot({ path: resolve(output, 'owner-heatmap-dark.png'), animations: 'disabled' })
  }
  await language(page, 'kk')
  await page.goto('/owner/calendar')
  await expect(page.getByRole('heading', { name: 'Күнтізбе', exact: true, level: 1 })).toBeVisible()
  await language(page, 'en')
  for (const [path, name, selector] of [
    ['/owner', 'owner-overview', '.metric-grid .metric'],
    ['/owner/facilities', 'owner-facilities', '.table-region tbody tr'],
    [`/owner/calendar?facility=${venue}&date=${shiftDay(almatyToday(), 1)}`, 'owner-calendar', '.schedule-table tbody tr'],
    ['/owner/bookings', 'owner-reservations', '.table-region tbody tr'],
    ['/owner/matches', 'owner-matches', '.table-region tbody tr'],
    ['/owner/pricing', 'owner-pricing', '.pricing-actions'],
  ]) {
    await page.goto(path)
    await ready(page, selector)
    await screenshot(page, name)
  }

  const adminContext = await browser.newContext()
  const playerContext = await browser.newContext()
  const admin = await adminContext.newPage()
  const player = await playerContext.newPage()
  try {
    await signIn(admin, 'admin@demo.example.test')
    await admin.goto('/admin')
    await ready(admin, '.admin-kpi')
    await responsive(admin, 'admin-overview')
    await admin.getByRole('button', { name: 'Switch to dark theme' }).click()
    await admin.goto('/admin/users')
    await ready(admin, '.ops-record-table tbody tr')
    await expect(admin).toHaveTitle('User management | Oyna')
    await axe(admin)
    await screenshot(admin, 'admin-users-dark')
    await language(admin, 'ru')
    await expect(admin).toHaveTitle('Управление пользователями | Oyna')
    await ready(admin, '.ops-record-table tbody tr')
    await screenshot(admin, 'admin-users-russian-dark')
    await language(admin, 'en')
    await admin.goto('/admin/facilities/?status=APPROVED')
    await expect(admin).toHaveURL('/admin/facilities?status=APPROVED')
    await expect(admin.getByRole('heading', { name: 'Facility verification' })).toBeVisible()
    await admin.goto('/admin/reviews')
    await ready(admin, '.ops-record-table tbody tr')
    await screenshot(admin, 'admin-moderation-dark')

    await signIn(player, 'sprint5.captain@example.test')
    await player.goto('/bookings')
    await ready(player, '.booking-card')
    await screenshot(player, 'player-bookings')
    await player.goto(`/facilities/${venue}?date=${shiftDay(almatyToday(), 3)}`)
    await player.getByRole('button', { name: /10:00.*Available/ }).click()
    await player.getByRole('link', { name: 'Review reservation' }).click()
    await ready(player, '.checkout-summary')
    await screenshot(player, 'player-checkout')
    await player.goto('/splits')
    await ready(player, '.community-row-list article')
    await screenshot(player, 'player-splits')
    await player.goto('/notifications')
    await ready(player, '.notice-list')
    await expect((await player.request.get('/api/v1/admin/users/')).status()).toBe(403)
    await player.getByRole('button', { name: 'Switch to dark theme' }).click()
    await axe(player)
    await screenshot(player, 'player-notifications-dark')
  } finally {
    await adminContext.close()
    await playerContext.close()
  }
})

test('final request limits and CSRF reject unauthorized writes', async ({ request }) => {
  const oversized = await request.post('/api/v1/auth/login/', { data: { email: 'invalid@example.test', password: 'X'.repeat(40000) } })
  expect(oversized.status()).toBe(413)
  const unauthenticated = await request.post('/api/v1/auth/login/', { data: { email: 'invalid@example.test', password: 'Invalid-Password' } })
  expect(unauthenticated.status()).toBe(403)
  expect((await unauthenticated.json()).error.code).toBe('CSRF_FAILED')
})
