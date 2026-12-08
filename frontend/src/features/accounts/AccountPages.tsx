import { t, validateMessage } from '../../shared/i18n'
import { useId, useRef, useState } from 'react'
import type { ComponentProps, FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../../shared/api'
import { Feedback } from '../../shared/Feedback'
import { roleLabels, useSession } from './Session'
import type { User } from './Session'

function AuthField({ label, errors, hint, ...props }: ComponentProps<'input'> & {
  label: string
  errors?: string[]
  hint?: string
}) {
  const id = useId()
  const feedbackId = errors?.length || hint ? `${id}-feedback` : undefined
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input {...props} id={id} aria-invalid={errors?.length ? true : undefined} aria-describedby={feedbackId} />
      {errors?.length
        ? <div className="field-error" id={feedbackId}>{errors.map(validateMessage).join(' ')}</div>
        : hint && <div className="field-hint" id={feedbackId}>{t(hint)}</div>}
    </div>
  )
}

export function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const isRegister = mode === 'register'
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const { session, setUser, retry } = useSession()
  const [pending, setPending] = useState(false)
  const submitting = useRef(false)
  const [error, setError] = useState<ApiError | null>(null)
  const registration = location.state?.registration as { email: string } | undefined

  const requested = location.state?.returnTo
  const destination = typeof requested === 'string' && (
    /^\/facilities\/[a-f\d-]{36}\/reserve\?/.test(requested) ||
    /^\/(?:matches|community\/teams)\/[a-f\d-]{36}$/.test(requested) ||
    requested === '/notifications' || requested.startsWith('/notifications?')
  ) ? requested : '/profile'


  if (session.status === 'authenticated') return <Navigate to={destination} replace />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting.current) return
    submitting.current = true
    const body = Object.fromEntries(new FormData(event.currentTarget))
    setPending(true)
    setError(null)
    try {
      const user = await api<User>(`/auth/${mode}/`, { body })
      if (isRegister) {
        navigate('/login', { replace: true, state: { registration: { email: user.email }, returnTo: destination } })
      } else {
        setUser(user)
        navigate(destination, { replace: true })
      }
    } catch (failure) {
      if (failure instanceof ApiError) setError(failure)
      else setError(new ApiError(0, { code: 'UNKNOWN_ERROR', message: 'Try again shortly.' }))
    } finally {
      submitting.current = false
      setPending(false)
    }
  }

  return (
    <section className="auth-layout">
      <aside className="auth-art" aria-hidden="true">
        <div className="auth-art-copy">
          <span className="eyebrow">{t("ALMATY / FOOTBALL COMMUNITY")}</span>
          <p>{t("Find your pitch.")}<br /><strong>{t("Find your people.")}</strong></p>
        </div>
      </aside>
      <div className="auth-panel">
        <span className="eyebrow">{t("OYNA ACCOUNT")}</span>
        <h1>{isRegister ? t("Create your account") : t("Welcome back")}</h1>
        <p className="muted">{isRegister ? t("Join Oyna as a player or a venue owner.") : t("Sign in to your Oyna account.")}</p>
        {session.status === 'error' && (
          <div role="alert" className="message message-error">
            {session.message} <button className="text-link" type="button" onClick={retry}>{t("Retry session")}</button>
          </div>
        )}
        {!isRegister && registration && <div className="message" role="status">{t("Account created. Sign in to continue.")}</div>}
        <form className="auth-form" onSubmit={submit}>
          {error && (
            <div className="message message-error" role="alert">
              {error.message} {error.fields.non_field_errors?.map(validateMessage).join(' ')}
            </div>
          )}
          <fieldset disabled={pending || session.status === 'loading'} className="auth-fields" aria-label={t("Account details")}>
            {isRegister && <AuthField label={t("Display name")} name="display_name" autoComplete="nickname" required maxLength={80} errors={error?.fields.display_name} />}
            <AuthField label={t("Email address")} name="email" type="email" autoComplete="email" required maxLength={254} defaultValue={registration?.email} errors={error?.fields.email} />
            {isRegister && (
              <div className="field">
                <label htmlFor="account-role">{t("Account type")}</label>
                <select id="account-role" name="role" aria-describedby="role-hint" aria-invalid={error?.fields.role?.length ? true : undefined} defaultValue={params.get('role') === 'owner' ? 'OWNER' : 'PLAYER'}>
                  <option value="PLAYER">{t("Player")}</option>
                  <option value="OWNER">{t("Venue owner")}</option>
                </select>
                <p className={error?.fields.role ? 'field-error' : 'field-hint'} id="role-hint">
                  {error?.fields.role?.map(validateMessage).join(' ') ?? t("Venue owner accounts require approval.")}
                </p>
              </div>
            )}
            <AuthField label={t("Password")} name="password" type="password" required autoComplete={isRegister ? 'new-password' : 'current-password'} minLength={isRegister ? 12 : undefined} maxLength={128} hint={isRegister ? 'Use at least 12 characters.' : undefined} errors={error?.fields.password} />
            <button className="button button-primary w-full" type="submit">
              {pending ? (isRegister ? t("Creating account…") : t("Signing in…")) : (isRegister ? t("Create account") : t("Sign in"))}
            </button>
          </fieldset>
        </form>
        <p className="muted account-alternative">
          {isRegister ? t("Already have an account?") : t("New to Oyna?")}{' '}
          <Link className="text-link" to={isRegister ? '/login' : '/register'} state={{ returnTo: destination }}>
            {isRegister ? t("Sign in") : t("Create an account")}
          </Link>
        </p>
      </div>
    </section>
  )
}

const ownerStatuses = { PENDING: 'Pending approval', APPROVED: 'Approved', REJECTED: 'Rejected' }

export function ProfilePage() {
  const { session, setUser, retry } = useSession()
  const navigate = useNavigate()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function signOut() {
    setPending(true)
    setError('')
    try {
      await api<void>('/auth/logout/', { body: {} })
    } catch (failure) {
      if (!(failure instanceof ApiError && failure.status === 401)) {
        setError(failure instanceof Error ? failure.message : 'Try again shortly.')
        setPending(false)
        return
      }
    }
    setUser(null)
    navigate('/login', { replace: true })
  }

  if (session.status === 'loading') return <Feedback title={t("Checking your session…")} />
  if (session.status === 'error') return (
    <Feedback title={t("Session unavailable")} error>
      <p>{session.message}</p>
      <button className="button button-outline" onClick={retry}>{t("Try again")}</button>
    </Feedback>
  )
  if (session.status !== 'authenticated') return <Navigate to="/login" replace />

  const { user } = session
  return (
    <section className={`profile-layout ${user.role === 'PLAYER' ? 'profile-player' : ''}`}>
      {user.role !== 'PLAYER' && (
        <aside className="workspace">
          <span className="brand" aria-label={t("Oyna")}>{t("oyna")}<span>.</span></span>
          <span className="eyebrow">{user.role === 'OWNER' ? t("OYNA BUSINESS") : t("OYNA ADMIN")}</span>
          <span className="workspace-current">{t("Account overview")}</span>
        </aside>
      )}
      <div className="profile-content">
        <span className="eyebrow">{user.role === 'PLAYER' ? t("OYNA / PLAY") : t("WORKSPACE")}</span>
        <h1>{user.role === 'PLAYER' ? t("My account") : t("Account overview")}</h1>
        <div className="profile-card">
          <div className="flex flex-wrap items-center gap-3">
            <h2>{user.display_name}</h2>
            <span className="pill">{t(roleLabels[user.role])}</span>
          </div>
          <dl className="profile-details">
            <div><dt>{t("Email address")}</dt><dd>{user.email}</dd></div>
            {user.owner_status && (
              <div>
                <dt>{t("Owner verification")}</dt>
                <dd><span className={`pill ${user.owner_status === 'PENDING' ? 'pill-pending' : ''}`}>
                  {t(ownerStatuses[user.owner_status])}
                </span></dd>
              </div>
            )}
          </dl>
          {error && <p className="message message-error" role="alert">{error}</p>}
          <div className="flex flex-wrap gap-3">
            {user.role === 'OWNER' && <Link className="button button-primary" to="/owner">{t("Open Oyna Business")}</Link>}
            {user.role === 'ADMIN' && <Link className="button button-primary" to="/admin/owners">{t("Open review queues")}</Link>}
            {user.role === 'PLAYER' && <><Link className="button button-primary" to="/facilities">{t("Explore pitches")}</Link><Link className="button button-outline" to="/participations">{t("My matches")}</Link><Link className="button button-outline" to="/community/profile">{t("My player profile")}</Link><Link className="button button-outline" to="/splits">{t("My booking splits")}</Link></>}
            <button className="button button-outline" onClick={signOut} disabled={pending}>{pending ? t("Signing out…") : t("Sign out")}</button>
          </div>
        </div>
      </div>
    </section>
  )
}
