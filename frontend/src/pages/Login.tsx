import { useEffect, useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import GoogleSignInButton from '../components/GoogleSignInButton'
import { extractApiError } from '../services/errors'
import { useAuthStore } from '../store/auth'
import { isMfaRequired } from '../types/auth'

function Login() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const status = useAuthStore((s) => s.status)
  const hydrated = useAuthStore((s) => s.hydrated)
  const login = useAuthStore((s) => s.login)
  const loginMfa = useAuthStore((s) => s.loginMfa)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [totp, setTotp] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || '/dashboard'
  useEffect(() => {
    if (hydrated && status === 'authenticated') {
      navigate(from, { replace: true })
    }
  }, [hydrated, status, navigate, from])

  async function onSubmitCredentials(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      const res = await login({ email, password })
      if (!isMfaRequired(res)) {
        navigate(from, { replace: true })
      }
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  async function onSubmitMfa(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await loginMfa(totp)
      navigate(from, { replace: true })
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
          {status === 'mfa-required' ? (
            <>
              <div className="kicker">{t('auth.login.step2')}</div>
              <h1>
                {t('auth.login.verifyPre')} <em>{t('auth.login.verifyEm')}</em>.
              </h1>
              <p className="lede">
                {t('auth.login.verifyLede')}
              </p>
              <form onSubmit={onSubmitMfa} className="auth-form" noValidate>
                <div className="field">
                  <label htmlFor="totp">
                    {t('auth.login.totpCode')}
                    <span className="hint">{t('auth.login.sixDigits')}</span>
                  </label>
                  <input
                    id="totp"
                    name="totp"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    required
                    value={totp}
                    onChange={(e) => setTotp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    autoFocus
                  />
                </div>
                {error && <div className="auth-error">{error}</div>}
                <button
                  type="submit"
                  className="btn btn--primary btn--lg auth-submit"
                  disabled={submitting || totp.length !== 6}
                >
                  {submitting ? t('auth.login.verifying') : t('auth.login.confirm')}
                </button>
              </form>
            </>
          ) : (
            <>
              <div className="kicker">{t('auth.login.kicker')}</div>
              <h1>
                {t('auth.login.titlePre')} <em>{t('auth.login.titleEm')}</em>.
              </h1>
              <p className="lede">
                {t('auth.login.lede')}
              </p>
              <GoogleSignInButton />
              <div className="auth-divider" role="separator" aria-label={t('auth.login.orSep')}><span>{t('auth.login.orSep')}</span></div>
              <form onSubmit={onSubmitCredentials} className="auth-form" noValidate>
                <div className="field">
                  <label htmlFor="email">{t('auth.login.email')}</label>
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
                <div className="field">
                  <label htmlFor="password">{t('auth.login.password')}</label>
                  <input
                    id="password"
                    name="password"
                    type="password"
                    autoComplete="current-password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </div>
                {error && <div className="auth-error">{error}</div>}
                <button
                  type="submit"
                  className="btn btn--primary btn--lg auth-submit"
                  disabled={submitting || !email || !password}
                >
                  {submitting ? t('auth.login.submitting') : t('auth.login.submit')}
                </button>
                <div className="auth-secondary">
                  <Link to="/forgot-password" className="auth-link">
                    {t('auth.login.forgot')}
                  </Link>
                </div>
              </form>
              <p className="auth-footer">
                {t('auth.login.noAccount')}{' '}
                <Link to="/register" className="auth-link">
                  {t('auth.login.register')}
                </Link>
              </p>
            </>
          )}
        </div>
      </main>
    </div>
  )
}

export default Login
