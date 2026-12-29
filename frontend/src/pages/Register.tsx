import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import GoogleSignInButton from '../components/GoogleSignInButton'
import { extractApiError } from '../services/errors'
import { useAuthStore } from '../store/auth'

function Register() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const register = useAuthStore((s) => s.register)
  const login = useAuthStore((s) => s.login)

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [acceptedTerms, setAcceptedTerms] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const passwordMismatch = confirm.length > 0 && confirm !== password
  const passwordTooShort = password.length > 0 && password.length < 8
  const fullNameTooShort = fullName.trim().length > 0 && fullName.trim().length < 2

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (passwordMismatch) {
      setError(t('auth.register.mismatch'))
      return
    }
    if (passwordTooShort) {
      setError(t('auth.register.tooShort'))
      return
    }
    if (fullName.trim().length < 2) {
      setError(t('auth.register.nameRequired'))
      return
    }
    setSubmitting(true)
    try {
      await register({
        email,
        password,
        full_name: fullName.trim(),
        terms_accepted: true,
      })
      await login({ email, password })
      navigate('/dashboard', { replace: true })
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
          <div className="kicker">{t('auth.register.kicker')}</div>
          <h1>
            {t('auth.register.titlePre')} <em>{t('auth.register.titleEm')}</em>.
          </h1>
          <p className="lede">
            {t('auth.register.lede')}
          </p>
          <GoogleSignInButton label={t('auth.register.googleLabel')} />
          <div className="auth-divider" role="separator" aria-label={t('auth.login.orSep')}><span>{t('auth.login.orSep')}</span></div>
          <form onSubmit={onSubmit} className="auth-form" noValidate>
            <div className="field">
              <label htmlFor="fullName">{t('auth.register.fullName')}</label>
              <input
                id="fullName"
                name="fullName"
                type="text"
                autoComplete="name"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                aria-invalid={fullNameTooShort}
              />
              {fullNameTooShort && (
                <div className="auth-field-hint">{t('auth.register.fullNameMin')}</div>
              )}
            </div>
            <div className="field">
              <label htmlFor="email">{t('auth.register.email')}</label>
              <input
                id="email"
                name="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="password">
                {t('auth.register.password')}
                <span className="hint">{t('auth.register.passwordHint')}</span>
              </label>
              <input
                id="password"
                name="password"
                type="password"
                autoComplete="new-password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-invalid={passwordTooShort}
              />
            </div>
            <div className="field">
              <label htmlFor="confirm">{t('auth.register.confirm')}</label>
              <input
                id="confirm"
                name="confirm"
                type="password"
                autoComplete="new-password"
                required
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                aria-invalid={passwordMismatch}
              />
              {passwordMismatch && (
                <div className="auth-field-hint">{t('auth.register.mismatch')}</div>
              )}
            </div>
            <div className="field field--check">
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={acceptedTerms}
                  onChange={(e) => setAcceptedTerms(e.target.checked)}
                  required
                />
                <span>
                  {t('auth.register.termsLabelPre')}{' '}
                  <Link to="/legal/terms" className="auth-link" target="_blank">
                    {t('auth.register.termsLink')}
                  </Link>{' '}
                  <Trans i18nKey="auth.register.termsLabelTail">
                    <strong>investițiile la bursă implică risc</strong>
                  </Trans>
                </span>
              </label>
            </div>
            {error && <div className="auth-error">{error}</div>}
            <button
              type="submit"
              className="btn btn--primary btn--lg auth-submit"
              disabled={
                submitting ||
                !email ||
                !password ||
                !confirm ||
                !acceptedTerms ||
                fullName.trim().length < 2 ||
                passwordMismatch ||
                passwordTooShort
              }
            >
              {submitting ? t('auth.register.submitting') : t('auth.register.submit')}
            </button>
          </form>
          <p className="auth-footer">
            {t('auth.register.hasAccount')}{' '}
            <Link to="/login" className="auth-link">
              {t('auth.register.login')}
            </Link>
          </p>
        </div>
      </main>
    </div>
  )
}

export default Register
