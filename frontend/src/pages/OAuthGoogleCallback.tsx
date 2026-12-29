import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { authApi } from '../services/auth'
import { extractApiError } from '../services/errors'
import { useAuthStore } from '../store/auth'

function OAuthGoogleCallback() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const loginWithTokens = useAuthStore((s) => s.loginWithTokens)
  const ran = useRef(false)

  const code = params.get('code')
  const state = params.get('state')
  const oauthError = params.get('error')

  // Synchronous validation errors are derived during render — no need to
  // push them into state from inside the effect (avoids cascading renders
  // flagged by react-hooks/set-state-in-effect).
  const validationError = oauthError
    ? t('auth.oauth.googleRefused', { err: oauthError })
    : !code || !state
      ? t('auth.oauth.missingParams')
      : null

  // Only the async exchange result lives in state; setting it inside the
  // promise callback is the supported pattern, not a synchronous effect set.
  const [callbackError, setCallbackError] = useState<string | null>(null)
  const error = validationError ?? callbackError

  useEffect(() => {
    if (ran.current || validationError || !code || !state) return
    ran.current = true

    authApi
      .googleCallback(code, state)
      .then((tokens) => loginWithTokens(tokens))
      .then(() => navigate('/dashboard', { replace: true }))
      .catch((err) => setCallbackError(extractApiError(err)))
  }, [code, state, validationError, loginWithTokens, navigate])

  return (
    <div className="auth-shell">
      <header className="auth-masthead">
        <Link to="/" className="brand">
          DIPN<span className="amp">&amp;</span>Invest
        </Link>
      </header>
      <main className="auth-main">
        <div className="auth-card">
          {error ? (
            <>
              <div className="kicker">{t('auth.oauth.errKicker')}</div>
              <h1>
                {t('auth.oauth.errTitlePre')} <em>{t('auth.oauth.errTitleEm')}</em>.
              </h1>
              <div className="auth-error">{error}</div>
              <p className="auth-footer">
                <Link to="/login" className="auth-link">
                  {t('auth.oauth.backLogin')}
                </Link>
              </p>
            </>
          ) : (
            <>
              <div className="kicker">{t('auth.oauth.kicker')}</div>
              <h1>
                {t('auth.oauth.titlePre')} <em>{t('auth.oauth.titleEm')}</em>…
              </h1>
              <p className="lede">
                {t('auth.oauth.lede')}
              </p>
            </>
          )}
        </div>
      </main>
    </div>
  )
}

export default OAuthGoogleCallback
