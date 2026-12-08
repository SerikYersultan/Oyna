import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { t } from '../../shared/i18n'
import { useResource } from '../../shared/useResource'

const bellChanged = 'oyna:inbox-changed'
export const refreshBell = () => window.dispatchEvent(new Event(bellChanged))

export function InboxLink() {
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const update = () => setRevision(value => value + 1)
    window.addEventListener(bellChanged, update)
    return () => window.removeEventListener(bellChanged, update)
  }, [])
  const resource = useResource<{ unread_count: number }>(`/notifications/unread/?version=${revision}`, 18000)
  const count = resource.result.status === 'ready' ? resource.result.data.unread_count : 0
  const badge = count > 99 ? '99+' : String(count)
  const label = count ? `${t('Notifications')} · ${badge} ${t('unread')}` : t('Notifications')
  return <Link to="/notifications" className="button button-outline inbox-link" aria-label={label}>
    <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" />
    </svg>
    {count > 0 && <span className="inbox-badge" title={`${count} ${t('unread')}`}>{badge}</span>}
  </Link>
}

