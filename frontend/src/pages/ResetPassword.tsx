import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { accountApi } from '../services/account'
import { extractApiError } from '../services/errors'

function ResetPassword() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const token = params.get('token')

  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  const passwordTooShort = password.length > 0 && password.length < 8
  const mismatch = confirm.length > 0 && confirm !== password

  if (!token) {
    return <Navigate to="/forgot-password" replace />
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (passwordTooShort) {
      setError(t('auth.reset.tooShort'))
      return
    }
    if (mismatch) {
      setError(t('auth.reset.mismatch'))
      return
    }
    setSubmitting(true)
    try {
      await accountApi.resetPassword(token as string, password)
      setDone(true)
      window.setTimeout(() => navigate('/login', { replace: true }), 2200)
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
          {done ? (
            <>
              <div className="kicker">{t('auth.reset.doneKicker')}</div>
              <h1>
                {t('auth.reset.donePre')} <em>{t('auth.reset.doneEm')}</em>.
              </h1>
              <p className="lede">
                {t('auth.reset.doneLede')}
              </p>
            </>
          ) : (
            <>
              <div className="kicker">{t('auth.reset.kicker')}</div>
              <h1>
                {t('auth.reset.titlePre')} <em>{t('auth.reset.titleEm')}</em>.
              </h1>
              <p className="lede">
                {t('auth.reset.lede')}
              </p>
              <form onSubmit={onSubmit} className="auth-form" noValidate>
                <div className="field">
                  <label htmlFor="password">
                    {t('auth.reset.newPassword')}
                    <span className="hint">{t('auth.reset.passwordHint')}</span>
                  </label>
                  <input
                    id="password"
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    aria-invalid={passwordTooShort}
                    autoFocus
                  />
                </div>
                <div className="field">
                  <label htmlFor="confirm">{t('auth.reset.confirm')}</label>
                  <input
                    id="confirm"
                    type="password"
                    autoComplete="new-password"
                    required
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                    aria-invalid={mismatch}
                  />
                  {mismatch && (
                    <div className="auth-field-hint">{t('auth.reset.mismatch')}</div>
                  )}
                </div>
                {error && <div className="auth-error">{error}</div>}
                <button
                  type="submit"
                  className="btn btn--primary btn--lg auth-submit"
                  disabled={
                    submitting ||
                    !password ||
                    !confirm ||
                    passwordTooShort ||
                    mismatch
                  }
                >
                  {submitting ? t('auth.reset.submitting') : t('auth.reset.submit')}
                </button>
              </form>
              <p className="auth-footer">
                <Link to="/login" className="auth-link">
                  {t('auth.reset.backLogin')}
                </Link>
              </p>
            </>
          )}
        </div>
      </main>
    </div>
  )
}

export default ResetPassword
