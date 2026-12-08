import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Field, RequestError } from '../../shared/Form'
import { t } from '../../shared/i18n'
import { useMutation } from '../../shared/useMutation'
import { useSession } from '../accounts/Session'
import { OpsDialog } from '../operations/Controls'

export type Action = { kind: 'report' | 'reply' | 'facility'; id: string; initial?: string }

export function FeedbackDialog({ action, close, done }: { action: Action; close: () => void; done: () => void }) {
  const request = useMutation()
  const reply = action.kind === 'reply'
  const title = reply ? 'Write an owner response' : action.kind === 'facility' ? 'Report facility' : 'Report review'
  return <OpsDialog title={t(title)} close={close} pending={request.busy}>
    <form onSubmit={async event => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      const text = String(form.get('text'))
      const path = reply ? `/reviews/${action.id}/reply/` :
        action.kind === 'facility' ? `/facilities/${action.id}/report/` : `/reviews/${action.id}/report/`
      const result = await request.submit(path, reply ? { text } : { reason: text }, { method: reply ? 'PUT' : 'POST' })
      if (result) done()
    }}>
      <p className="muted">{t(reply ? 'Your response appears below the review.' : 'Share a reason with the moderation team.')}</p>
      <Field label={reply ? t("Response") : t("Report reason")}>{id =>
        <textarea id={id} name="text" required minLength={reply ? 1 : 8} maxLength={reply ? 1000 : 500} rows={4} defaultValue={action.initial ?? ''} />}</Field>
      <RequestError error={request.error} />
      <div className="action-row dialog-actions"><button className="button button-outline" type="button" data-dialog-initial onClick={close}>{t('Cancel')}</button>
        <button className="button button-primary" type="submit" disabled={request.busy}>{t(reply ? 'Save response' : 'Send report')}</button></div>
    </form>
  </OpsDialog>
}

export function FacilityReviewLink({ id }: { id: string }) {
  const { session } = useSession()
  const [isReporting, report] = useState(false)
  const [sent, setSent] = useState(false)
  return <section className="surface detail-panel">
    <h2>{t('Facility reviews')}</h2>
    <div className="action-row"><Link className="button button-outline" to={`/facilities/${id}/reviews`}>{t('Read verified reviews')}</Link>
      {session.status === 'authenticated' && <button className="text-link" onClick={() => report(true)}>{t('Report facility')}</button>}</div>
    {sent && <p className="message" role="status">{t('Report sent.')}</p>}
    {isReporting && <FeedbackDialog action={{ kind: 'facility', id }} close={() => report(false)} done={() => { report(false); setSent(true) }} />}
  </section>
}
