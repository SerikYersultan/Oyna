import { CommunityPage } from '../features/community/Discovery'
import { DiscoveryPage } from '../features/matches/Discovery'
import { MatchDetailPage } from '../features/matches/MatchDetail'
import { ParticipationPage, PaymentPage } from '../features/matches/Payments'
import { Component, lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { AuthPage, ProfilePage } from '../features/accounts/AccountPages'
import { roleLabels, useSession } from '../features/accounts/Session'
import { CheckoutPage } from '../features/bookings/Checkout'
import { FacilityDetailPage } from '../features/facilities/FacilityDetail'
import { CatalogPage, HomePage } from '../features/facilities/Facilities'
import { InboxLink } from '../features/operations/InboxLink'
import { changeLanguage, language, t, tf } from '../shared/i18n'
import type { Language } from '../shared/i18n'
import { Feedback } from '../shared/Feedback'


const BookingDetailsPage = lazy(() => import('../features/bookings/History').then(module => ({ default: module.BookingDetailsPage })))
const BookingsPage = lazy(() => import('../features/bookings/History').then(module => ({ default: module.BookingsPage })))
const OwnerReservationsPage = lazy(() => import('../features/business/Reservations').then(module => ({ default: module.OwnerReservationsPage })))
const AdminPage = lazy(() => import('../features/business/Admin').then(module => ({ default: module.AdminPage })))
const OwnerPage = lazy(() => import('../features/business/Owner').then(module => ({ default: module.OwnerPage })))
const AnalyticsPage = lazy(() => import('../features/operations/Analytics').then(module => ({ default: module.AnalyticsPage })))
const AdminOverviewPage = lazy(() => import('../features/operations/AdminWorkspace').then(module => ({ default: module.AdminOverviewPage })))
const AdminRecordsPage = lazy(() => import('../features/operations/AdminWorkspace').then(module => ({ default: module.AdminRecordsPage })))
const ReviewsPage = lazy(() => import('../features/reviews/Reviews').then(module => ({ default: module.ReviewsPage })))
const OwnerMatchesPage = lazy(() => import('../features/matches/OwnerMatches').then(module => ({ default: module.OwnerMatchesPage })))
const PricingPage = lazy(() => import('../features/pricing/Pricing').then(module => ({ default: module.PricingPage })))
const ConfigureSplitPage = lazy(() => import('../features/splits/Splits').then(module => ({ default: module.ConfigureSplitPage })))
const SplitDetailPage = lazy(() => import('../features/splits/Splits').then(module => ({ default: module.SplitDetailPage })))
const SplitsPage = lazy(() => import('../features/splits/Splits').then(module => ({ default: module.SplitsPage })))
const PlayerProfilePage = lazy(() => import('../features/community/Details').then(module => ({ default: module.PlayerProfilePage })))
const TeamDetailsPage = lazy(() => import('../features/community/Details').then(module => ({ default: module.TeamDetailsPage })))
const TeamRequestsPage = lazy(() => import('../features/community/Details').then(module => ({ default: module.TeamRequestsPage })))
const ProfileEditorPage = lazy(() => import('../features/community/Edit').then(module => ({ default: module.ProfileEditorPage })))
const TeamEditorPage = lazy(() => import('../features/community/Edit').then(module => ({ default: module.TeamEditorPage })))
const NotificationsPage = lazy(() => import('../features/operations/Notifications').then(module => ({ default: module.NotificationsPage })))

const showDemoBanner = import.meta.env.VITE_OYNA_DEMO_BANNER !== '0'

type Theme = 'light' | 'dark'

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem('oyna-theme')
    if (saved === 'light' || saved === 'dark') return saved
  } catch {
    // The toggle remains available when browser storage is blocked.
  }
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function ThemeIcon({ theme }: { theme: Theme }) {
  return (
    <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round">
      {theme === 'light'
        ? <path d="M20.8 14a9 9 0 0 1-10.7-10.7A9 9 0 1 0 20.8 14Z" />
        : <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5" /></>}
    </svg>
  )
}

const titles: Record<string, string> = {
  '/': 'Find your pitch',
  '/facilities': 'Sports venues',
  '/register': 'Create your account',
  '/login': 'Sign in',
  '/profile': 'My account',
  '/owner': 'Oyna Business',
  '/owner/facilities': 'Your facilities',
  '/owner/calendar': 'Facility schedule',
  '/owner/bookings': 'Facility reservations',
  '/bookings': 'My bookings',
  '/matches': 'Open matches',
  '/community/players': 'Find players',
  '/community/teams': 'Find teams',
  '/community/teams/new': 'Create a team',
  '/community/profile': 'My player profile',
  '/community/requests': 'Invitations and applications',
  '/splits': 'My booking splits',
  '/owner/pricing': 'Facility pricing',
  '/owner/matches': 'Open match management',
  '/participations': 'My matches',
  '/admin': 'Platform overview',
  '/owner/analytics': 'Analytics',
  '/admin/analytics': 'Platform analytics',
  '/notifications': 'Notifications',
  '/admin/users': 'User management',
  '/admin/reviews': 'Review moderation',
  '/admin/reports': 'Complaints and reports',
  '/admin/bookings': 'Booking inspection',
  '/admin/match-payments': 'Match mock payments',
  '/admin/split-payments': 'Split mock payments',
  '/admin/audit': 'Audit log',
  '/admin/owners': 'Owner verification',
  '/admin/facilities': 'Facility verification',
}

const routeTitles: [RegExp, string][] = [
  [/^\/community\/players\/[^/]+$/, 'Player profile'],
  [/^\/community\/teams\/[^/]+\/edit$/, 'Edit team'],
  [/^\/community\/teams\/[^/]+$/, 'Team profile'],
  [/^\/splits\/[^/]+$/, 'Booking split'],
  [/^\/bookings\/[^/]+\/split$/, 'Split this booking'],
  [/^\/bookings\/[^/]+$/, 'Reservation details'],
  [/^\/matches\/[^/]+$/, 'Match details'],
  [/^\/payments\/[^/]+$/, 'Mock payment'],
  [/^\/facilities\/[^/]+\/reserve$/, 'Review reservation'],
  [/^\/facilities\/[^/]+\/reviews$/, 'Facility reviews'],
  [/^\/facilities\/[^/]+$/, 'Venue details'],
]

class RouteErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) {
      return <Feedback title={t("Could not load this page")} error>
        <button className="button button-outline" onClick={() => window.location.reload()}>{t("Reload page")}</button>
      </Feedback>
    }
    return this.props.children
  }
}

export function App() {
  const [theme, setTheme] = useState(initialTheme)
  const [lang, setLang] = useState(language)
  const { session } = useSession()
  const location = useLocation()
  const pathname = location.pathname.replace(/\/+$/, '') || '/'
  const priorRoute = useRef(pathname)
  const main = useRef<HTMLElement>(null)
  const user = session.status === 'authenticated' ? session.user : null

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  useEffect(() => {
    document.documentElement.lang = lang
    document.title = `${t(titles[pathname] ?? routeTitles.find(([pattern]) => pattern.test(pathname))?.[1] ?? 'Page not found')} | Oyna`
    if (priorRoute.current !== pathname) {
      main.current?.focus({ preventScroll: true })
      window.scrollTo(0, 0)
      priorRoute.current = pathname
    }
  }, [pathname, lang])

  function toggleTheme() {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    try {
      localStorage.setItem('oyna-theme', next)
    } catch {
      // The selected theme still applies to the current page.
    }
  }

  if (location.pathname !== pathname) {
    return <Navigate to={{ pathname, search: location.search, hash: location.hash }} state={location.state} replace />
  }

  return (
    <>
      <a href="#main-content" className="skip-link">{t("Skip to content")}</a>
      {showDemoBanner && <div className="demo-banner">{t("DEMONSTRATION · SAMPLE VENUES · KAZAKHSTAN")}</div>}
      <div className="shell">
        <header className="site-header">
          <Link to="/" className="brand" aria-label={t("Oyna home")}>{t("oyna")}<span>.</span></Link>
          <nav className="site-nav" aria-label={t("Main navigation")}>
            <NavLink to="/" end>{t("Home")}</NavLink>
            <NavLink to="/facilities">{t("Find a venue")}</NavLink>
            <NavLink to="/matches">{t("Open matches")}</NavLink>
            <NavLink to="/community">{t("Community")}</NavLink>
            {user?.role === 'PLAYER' && <NavLink to="/bookings">{t("My bookings")}</NavLink>}
            {user?.role === 'OWNER' && <NavLink className="workspace-header-link" to="/owner">{t("Workspace")}</NavLink>}
            {user?.role === 'ADMIN' && <NavLink className="workspace-header-link" to="/admin">{t("Admin")}</NavLink>}
            {user && <NavLink to="/profile">{user.role === 'PLAYER' ? t("My account") : tf("{0} account", t(roleLabels[user.role]))}</NavLink>}
          </nav>
          <div className="header-actions">
            {user && <InboxLink key={user.id} />}
            <select className="language-select" aria-label={t('Language')} value={lang} onChange={event => {
              const value = event.target.value as Language
              changeLanguage(value)
              setLang(value)
            }}>
              <option value="en" lang="en">{t("EN")}</option><option value="ru" lang="ru">{t("RU")}</option><option value="kk" lang="kk">ҚАЗ</option>
            </select>
            <button className="button button-outline theme-toggle" type="button" onClick={toggleTheme} aria-label={tf("Switch to {0} theme", t(theme === 'light' ? 'dark' : 'light'))}>
              <ThemeIcon theme={theme} />
            </button>
            {!user && session.status !== 'loading' && <NavLink className="button button-outline header-login" to="/login">{t("Sign in")}</NavLink>}
          </div>
        </header>
        <main id="main-content" ref={main} tabIndex={-1}>
          <RouteErrorBoundary key={pathname + lang}><Suspense fallback={<Feedback title={t("Loading page…")} />}><Routes key={lang}>
            <Route path="/" element={<HomePage showOwnerCta={session.status === 'anonymous'} />} />
            <Route path="/facilities" element={<CatalogPage />} />
            <Route path="/facilities/:id" element={<FacilityDetailPage />} />
            <Route path="/facilities/:id/reserve" element={<CheckoutPage />} />
            <Route path="/facilities/:id/reviews" element={<ReviewsPage />} />
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/owner/analytics" element={<AnalyticsPage />} />
            <Route path="/admin" element={<AdminOverviewPage />} />
            <Route path="/admin/analytics" element={<AnalyticsPage admin />} />
            <Route path="/admin/:segment" element={<AdminRecordsPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/bookings/:id/split" element={<ConfigureSplitPage />} />
            <Route path="/splits" element={<SplitsPage />} />
            <Route path="/splits/:id" element={<SplitDetailPage />} />
            <Route path="/community" element={<Navigate to="/community/players" replace />} />
            <Route path="/community/players" element={<CommunityPage kind="players" />} />
            <Route path="/community/players/:id" element={<PlayerProfilePage />} />
            <Route path="/community/profile" element={<ProfileEditorPage />} />
            <Route path="/community/teams" element={<CommunityPage kind="teams" />} />
            <Route path="/community/teams/new" element={<TeamEditorPage />} />
            <Route path="/community/teams/:id" element={<TeamDetailsPage />} />
            <Route path="/community/teams/:id/edit" element={<TeamEditorPage />} />
            <Route path="/community/requests" element={<TeamRequestsPage />} />
            <Route path="/owner/pricing" element={<PricingPage />} />
            <Route path="/matches" element={<DiscoveryPage />} />
            <Route path="/matches/:id" element={<MatchDetailPage />} />
            <Route path="/payments/:id" element={<PaymentPage />} />
            <Route path="/participations" element={<ParticipationPage />} />
            <Route path="/owner/matches" element={<OwnerMatchesPage />} />
            <Route path="/bookings/:id" element={<BookingDetailsPage />} />
            <Route path="/owner" element={<OwnerPage />} />
            <Route path="/owner/facilities" element={<OwnerPage />} />
            <Route path="/owner/calendar" element={<OwnerPage />} />
            <Route path="/owner/bookings" element={<OwnerReservationsPage />} />
            <Route path="/admin/owners" element={<AdminPage />} />
            <Route path="/admin/facilities" element={<AdminPage />} />
            <Route path="/login" element={<AuthPage key="login" mode="login" />} />
            <Route path="/register" element={<AuthPage key="register" mode="register" />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="*" element={
              <section className="feedback">
                <h1>{t("Page not found")}</h1>
                <Link className="button button-primary" to="/">{t("Back to home")}</Link>
              </section>
            } />
          </Routes></Suspense></RouteErrorBoundary>
        </main>
        <footer className="site-footer">
          <span><strong>{t("oyna.")}</strong> <span className="footer-tagline">{t("Find your pitch.")}</span></span>
          <span>{t(showDemoBanner ? "Kazakhstan · Fictional venue data" : "Kazakhstan")}</span>
        </footer>
      </div>
    </>
  )
}
