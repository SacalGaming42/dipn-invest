import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { authApi } from '../services/auth'
import { extractApiError } from '../services/errors'

interface GoogleSignInButtonProps {
  label?: string
}

function GoogleSignInButton({ label }: GoogleSignInButtonProps) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const resolvedLabel = label ?? t('auth.google.default')

  async function start() {
    setError(null)
    setBusy(true)
    try {
      const { url } = await authApi.googleStart()
      window.location.assign(url)
    } catch (err) {
      setError(extractApiError(err))
      setBusy(false)
    }
  }

  return (
    <>
      <button
        type="button"
        className="auth-google-btn"
        onClick={start}
        disabled={busy}
        aria-label={t('auth.google.aria')}
      >
        <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true">
          <path fill="#EA4335" d="M9 3.48c1.69 0 3.21.58 4.4 1.72l3.29-3.29C14.66.92 12.06 0 9 0 5.48 0 2.44 2.02.96 4.96l3.83 2.97C5.52 5.4 7.1 3.48 9 3.48z"/>
          <path fill="#34A853" d="M17.64 9.21c0-.61-.05-1.2-.15-1.77H9v3.42h4.84c-.21 1.12-.84 2.07-1.79 2.71l2.9 2.25c1.69-1.56 2.69-3.85 2.69-6.61z"/>
          <path fill="#FBBC05" d="M4.79 10.66A5.41 5.41 0 0 1 4.5 9c0-.58.1-1.14.27-1.66L.96 4.37C.35 5.6 0 7.04 0 9c0 1.96.35 3.4.96 4.63l3.83-2.97z"/>
          <path fill="#4285F4" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.9-2.25c-.8.54-1.83.87-3.06.87-2.35 0-4.34-1.59-5.05-3.72L.96 13.7C2.44 16.65 5.48 18 9 18z"/>
        </svg>
        <span>{busy ? t('auth.google.redirecting') : resolvedLabel}</span>
      </button>
      {error && <div className="auth-error auth-error--inline">{error}</div>}
    </>
  )
}

export default GoogleSignInButton
