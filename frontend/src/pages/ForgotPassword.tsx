import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import { accountApi } from '../services/account'
import { extractApiError } from '../services/errors'

function ForgotPassword() {
  const { t } = useTranslation()
  const [email, setEmail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await accountApi.forgotPassword(email)
      setSent(true)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-shell">
      <header className="auth-masthead">
        <Link to="/" className="brand">
          DIPN<span className="amp">&amp;</span>Invest
        </Link>
      </header>
      <main className="auth-main">
        <div className="auth-card">
          {sent ? (
            <>
              <div className="kicker">{t('auth.forgot.sentKicker')}</div>
              <h1>
                {t('auth.forgot.sentTitlePre')} <em>{t('auth.forgot.sentTitleEm')}</em>.
              </h1>
              <p className="lede">
                <Trans i18nKey="auth.forgot.sentLede" values={{ email }}>
                  <strong>{email}</strong>
                </Trans>
              </p>
              <p className="auth-footer">
                <Link to="/login" className="auth-link">
                  {t('auth.forgot.backLogin')}
                </Link>
              </p>
            </>
          ) : (
            <>
              <div className="kicker">{t('auth.forgot.kicker')}</div>
              <h1>
                {t('auth.forgot.titlePre')} <em>{t('auth.forgot.titleEm')}</em>?
              </h1>
              <p className="lede">
                {t('auth.forgot.lede')}
              </p>
              <form onSubmit={onSubmit} className="auth-form" noValidate>
                <div className="field">
                  <label htmlFor="email">{t('auth.forgot.email')}</label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoFocus
                  />
                </div>
                {error && <div className="auth-error">{error}</div>}
                <button
                  type="submit"
                  className="btn btn--primary btn--lg auth-submit"
                  disabled={submitting || !email}
                >
                  {submitting ? t('auth.forgot.submitting') : t('auth.forgot.submit')}
                </button>
              </form>
              <p className="auth-footer">
                <Link to="/login" className="auth-link">
                  {t('auth.forgot.backLogin')}
                </Link>
              </p>
            </>
          )}
        </div>
      </main>
    </div>
  )
}

export default ForgotPassword
