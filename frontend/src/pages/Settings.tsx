import { useEffect, useRef, useState, type FormEvent } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import i18n from '../i18n'
import { useFetch } from '../hooks/useFetch'
import { useFocusTrap } from '../hooks/useFocusTrap'
import { usePlans } from '../hooks/usePlans'
import { accountApi } from '../services/account'
import { authApi } from '../services/auth'
import { extractApiError } from '../services/errors'
import { mfaApi } from '../services/mfa'
import { fcmApi } from '../services/fcm'
import { subscriptionsApi } from '../services/subscriptions'
import { useAuthStore } from '../store/auth'
import AccountTypeBadge from '../components/AccountTypeBadge'
import KYC from './KYC'
import type { MfaSetupResponse } from '../types/account'
import type { User } from '../types/auth'
import { fmtMoney } from '../utils/format'

type Tab = 'profile' | 'security' | 'sessions' | 'notifications' | 'subscription' | 'kyc' | 'danger'

const TAB_DEFS: { id: Tab; tabKey: string; kicker: string }[] = [
  { id: 'profile', tabKey: 'settings.tabs.profile', kicker: 'I' },
  { id: 'security', tabKey: 'settings.tabs.security', kicker: 'II' },
  { id: 'sessions', tabKey: 'settings.tabs.sessions', kicker: 'III' },
  { id: 'notifications', tabKey: 'settings.tabs.notifications', kicker: 'IV' },
  { id: 'subscription', tabKey: 'settings.tabs.subscription', kicker: 'V' },
  { id: 'kyc', tabKey: 'settings.tabs.kyc', kicker: 'VI' },
  { id: 'danger', tabKey: 'settings.tabs.delete', kicker: 'VII' },
]

function Settings() {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  // The URL is the single source of truth for the active tab — deriving (not
  // mirroring into state) is what makes browser back/forward switch sections.
  const queryTab = searchParams.get('tab')
  const tab: Tab = TAB_DEFS.find((t) => t.id === queryTab)?.id ?? 'profile'
  const setTab = (next: Tab) => {
    const params = new URLSearchParams(searchParams)
    params.set('tab', next)
    setSearchParams(params)
  }

  return (
    <>
      <div className="crumb">
        <span className="left">{t('settings.pageKicker')}</span>
        <span>{t(TAB_DEFS.find((d) => d.id === tab)?.tabKey ?? '')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('settings.pageKicker')}</div>
          <h1>{t('settings.pageTitle')}</h1>
          <p className="lede">{t('settings.pageLede')}</p>
        </div>
      </div>

      <div className="settings-layout">
        <nav className="settings-tabs" aria-label={t('settings.pageTitle')}>
          <ol>
            {TAB_DEFS.map((def) => (
              <li key={def.id}>
                <button
                  type="button"
                  className={def.id === tab ? 'active' : ''}
                  onClick={() => setTab(def.id)}
                  aria-current={def.id === tab ? 'page' : undefined}
                >
                  <span className="kick">{def.kicker}</span>
                  {t(def.tabKey)}
                </button>
              </li>
            ))}
          </ol>
        </nav>

        <div className="settings-content">
          {tab === 'profile' && <ProfileSection />}
          {tab === 'security' && <SecuritySection />}
          {tab === 'sessions' && <SessionsSection />}
          {tab === 'notifications' && <NotificationsSection />}
          {tab === 'subscription' && <SubscriptionSection />}
          {tab === 'kyc' && <KYC embedded />}
          {tab === 'danger' && <DangerSection />}
        </div>
      </div>
    </>
  )
}

/* ============================================================
   PROFILE
   ============================================================ */
function ProfileSection() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const loadProfile = useAuthStore((s) => s.loadProfile)

  const [fullName, setFullName] = useState(user?.full_name ?? '')
  const [language, setLanguage] = useState<'ro' | 'en'>(
    user?.language === 'en' ? 'en' : 'ro',
  )
  const [saving, setSaving] = useState(false)
  const [profileMsg, setProfileMsg] = useState<string | null>(null)
  const [profileErr, setProfileErr] = useState<string | null>(null)

  const [newEmail, setNewEmail] = useState('')
  const [emailPwd, setEmailPwd] = useState('')
  const [emailSaving, setEmailSaving] = useState(false)
  const [emailMsg, setEmailMsg] = useState<string | null>(null)
  const [emailErr, setEmailErr] = useState<string | null>(null)

  async function saveProfile(e: FormEvent) {
    e.preventDefault()
    setProfileMsg(null)
    setProfileErr(null)
    setSaving(true)
    try {
      await authApi.updateProfile({ full_name: fullName, language })
      await loadProfile()
      setProfileMsg(t('settings.profileSaved'))
    } catch (err) {
      setProfileErr(extractApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function startEmailChange(e: FormEvent) {
    e.preventDefault()
    setEmailMsg(null)
    setEmailErr(null)
    setEmailSaving(true)
    try {
      await accountApi.changeEmail({ new_email: newEmail, password: emailPwd })
      setEmailMsg(t('settings.profile.emailSentMsg'))
      setNewEmail('')
      setEmailPwd('')
    } catch (err) {
      setEmailErr(extractApiError(err))
    } finally {
      setEmailSaving(false)
    }
  }

  return (
    <>
      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('settings.profile.chapterPersonal')}</span>
            <h2>
              {t('settings.profile.whoAreYouPre')} <em>{t('settings.profile.whoAreYouEm')}</em>
            </h2>
          </div>
          {user?.account_type && (
            <div className="right">
              <AccountTypeBadge type={user.account_type} />
            </div>
          )}
        </div>
        <form onSubmit={saveProfile} className="settings-form">
          <div className="field-row">
            <div className="field">
              <label htmlFor="full-name">{t('common.fullName')}</label>
              <input
                id="full-name"
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                autoComplete="name"
              />
            </div>
            <div className="field">
              <label htmlFor="lang">{t('common.language')}</label>
              <select
                id="lang"
                value={language}
                onChange={(e) => {
                  const next = e.target.value as 'ro' | 'en'
                  setLanguage(next)
                  // Apply the change immediately so the user sees the effect
                  // before submitting the form. The backend save still happens
                  // on submit to persist the preference across devices.
                  void i18n.changeLanguage(next)
                }}
              >
                <option value="ro">{t('common.languageRo')}</option>
                <option value="en">{t('common.languageEn')}</option>
              </select>
              <small className="field-hint">{t('settings.languageHint')}</small>
            </div>
          </div>
          <div className="settings-actions">
            <button type="submit" className="btn btn--primary" disabled={saving}>
              {saving ? t('common.saving') : t('common.save')}
            </button>
            {profileMsg && <span className="settings-ok">{profileMsg}</span>}
            {profileErr && <span className="settings-err">{profileErr}</span>}
          </div>
        </form>
      </div>

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('settings.profile.chapterEmail')}</span>
            <h2>
              {t('settings.profile.contactPre')} <em>{t('settings.profile.contactEm')}</em>
            </h2>
          </div>
          <div className="right">
            <span>{t('settings.profile.current')} {user?.email ?? '—'}</span>
          </div>
        </div>
        <form onSubmit={startEmailChange} className="settings-form">
          <div className="field-row">
            <div className="field">
              <label htmlFor="new-email">{t('settings.profile.newEmail')}</label>
              <input
                id="new-email"
                type="email"
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                autoComplete="email"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="email-pwd">{t('settings.profile.currentPassword')}</label>
              <input
                id="email-pwd"
                type="password"
                value={emailPwd}
                onChange={(e) => setEmailPwd(e.target.value)}
                autoComplete="current-password"
                required
              />
            </div>
          </div>
          <div className="settings-actions">
            <button
              type="submit"
              className="btn btn--primary"
              disabled={emailSaving || !newEmail || !emailPwd}
            >
              {emailSaving ? t('settings.profile.emailChangeSending') : t('settings.profile.changeEmailBtn')}
            </button>
            {emailMsg && <span className="settings-ok">{emailMsg}</span>}
            {emailErr && <span className="settings-err">{emailErr}</span>}
          </div>
        </form>
      </div>
    </>
  )
}

/* ============================================================
   SECURITY — password + MFA
   ============================================================ */
function SecuritySection() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const loadProfile = useAuthStore((s) => s.loadProfile)

  const [curPwd, setCurPwd] = useState('')
  const [newPwd, setNewPwd] = useState('')
  const [pwdSaving, setPwdSaving] = useState(false)
  const [pwdMsg, setPwdMsg] = useState<string | null>(null)
  const [pwdErr, setPwdErr] = useState<string | null>(null)

  const [setupData, setSetupData] = useState<MfaSetupResponse | null>(null)
  const [mfaCode, setMfaCode] = useState('')
  const [mfaPwd, setMfaPwd] = useState('')
  const [mfaBusy, setMfaBusy] = useState(false)
  const [mfaErr, setMfaErr] = useState<string | null>(null)
  const [mfaMsg, setMfaMsg] = useState<string | null>(null)
  const mfaSetupRef = useRef<HTMLDivElement>(null)

  // When the QR + code form first appears, pull it into view so the user
  // doesn't think the button did nothing on a tall settings page.
  useEffect(() => {
    if (setupData && mfaSetupRef.current) {
      mfaSetupRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [setupData])

  async function submitPwd(e: FormEvent) {
    e.preventDefault()
    setPwdMsg(null)
    setPwdErr(null)
    setPwdSaving(true)
    try {
      await accountApi.changePassword({
        current_password: curPwd,
        new_password: newPwd,
      })
      setCurPwd('')
      setNewPwd('')
      setPwdMsg(t('settings.security.passwordChanged'))
    } catch (err) {
      setPwdErr(extractApiError(err))
    } finally {
      setPwdSaving(false)
    }
  }

  async function enrollMfa() {
    setMfaErr(null)
    setMfaMsg(null)
    setMfaBusy(true)
    try {
      const data = await mfaApi.setup()
      setSetupData(data)
    } catch (err) {
      setMfaErr(extractApiError(err))
    } finally {
      setMfaBusy(false)
    }
  }

  async function verifyMfa(e: FormEvent) {
    e.preventDefault()
    setMfaErr(null)
    setMfaBusy(true)
    try {
      await mfaApi.verify(mfaCode)
      setMfaCode('')
      setSetupData(null)
      await loadProfile()
      setMfaMsg(t('settings.security.mfaActivated'))
    } catch (err) {
      setMfaErr(extractApiError(err))
    } finally {
      setMfaBusy(false)
    }
  }

  async function disableMfa(e: FormEvent) {
    e.preventDefault()
    setMfaErr(null)
    setMfaBusy(true)
    try {
      await mfaApi.disable(mfaPwd, mfaCode)
      setMfaPwd('')
      setMfaCode('')
      await loadProfile()
      setMfaMsg(t('settings.security.mfaDisabled'))
    } catch (err) {
      setMfaErr(extractApiError(err))
    } finally {
      setMfaBusy(false)
    }
  }

  return (
    <>
      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('settings.security.chapterPassword')}</span>
            <h2>
              {t('settings.security.changePre')} <em>{t('settings.security.changeEm')}</em>
            </h2>
          </div>
        </div>
        <form onSubmit={submitPwd} className="settings-form">
          <div className="field-row">
            <div className="field">
              <label htmlFor="cur-pwd">{t('settings.profile.currentPassword')}</label>
              <input
                id="cur-pwd"
                type="password"
                value={curPwd}
                onChange={(e) => setCurPwd(e.target.value)}
                autoComplete="current-password"
                required
                minLength={8}
              />
            </div>
            <div className="field">
              <label htmlFor="new-pwd">{t('settings.security.newPassword')}</label>
              <input
                id="new-pwd"
                type="password"
                value={newPwd}
                onChange={(e) => setNewPwd(e.target.value)}
                autoComplete="new-password"
                required
                minLength={8}
              />
            </div>
          </div>
          <div className="settings-actions">
            <button
              type="submit"
              className="btn btn--primary"
              disabled={pwdSaving || !curPwd || newPwd.length < 8}
            >
              {pwdSaving ? t('common.saving') : t('settings.security.savePassword')}
            </button>
            {pwdMsg && <span className="settings-ok">{pwdMsg}</span>}
            {pwdErr && <span className="settings-err">{pwdErr}</span>}
          </div>
        </form>
      </div>

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('settings.security.chapter2FA')}</span>
            <h2>
              {t('settings.security.verifyPre')} <em>{t('settings.security.verifyEm')}</em>
            </h2>
          </div>
          <div className="right">
            <span className={`pill ${user?.mfa_enabled ? 'gain' : 'loss'}`}>
              {user?.mfa_enabled ? t('settings.security.statusActive') : t('settings.security.statusInactive')}
            </span>
          </div>
        </div>

        {!user?.mfa_enabled && !setupData && (
          <div className="settings-form">
            <p className="settings-lede">
              {t('settings.security.enroll2FALede')}
            </p>
            <div className="settings-actions">
              <button
                type="button"
                className="btn btn--primary"
                onClick={enrollMfa}
                disabled={mfaBusy}
              >
                {mfaBusy ? t('settings.security.generating') : t('settings.security.enable2FA')}
              </button>
              {mfaErr && <span className="settings-err">{mfaErr}</span>}
              {mfaMsg && <span className="settings-ok">{mfaMsg}</span>}
            </div>
          </div>
        )}

        {setupData && (
          <div className="settings-form mfa-setup" ref={mfaSetupRef}>
            <p className="settings-lede">
              {t('settings.security.qrLede')}
            </p>
            <div className="mfa-enroll">
              <div className="mfa-qr">
                <QRCodeSVG
                  value={setupData.otpauth_uri}
                  size={200}
                  level="M"
                  marginSize={2}
                />
              </div>
              <div className="mfa-secret">
                <div className="kicker">{t('settings.security.secretKey')}</div>
                <code>{setupData.secret}</code>
                <p className="settings-hint">
                  {t('settings.security.secretHint')}
                </p>
                <form onSubmit={verifyMfa}>
                  <div className="field">
                    <label htmlFor="mfa-code">{t('settings.security.totpCode')}</label>
                    <input
                      id="mfa-code"
                      type="text"
                      inputMode="numeric"
                      pattern="[0-9]{6}"
                      maxLength={6}
                      value={mfaCode}
                      onChange={(e) =>
                        setMfaCode(
                          e.target.value.replace(/\D/g, '').slice(0, 6),
                        )
                      }
                      autoFocus
                      required
                    />
                  </div>
                  <div className="settings-actions">
                    <button
                      type="submit"
                      className="btn btn--primary"
                      disabled={mfaBusy || mfaCode.length !== 6}
                    >
                      {mfaBusy ? t('common.verifying') : t('common.confirm')}
                    </button>
                    <button
                      type="button"
                      className="btn btn--ghost"
                      onClick={() => setSetupData(null)}
                    >
                      {t('common.cancel')}
                    </button>
                    {mfaErr && <span className="settings-err">{mfaErr}</span>}
                  </div>
                </form>
              </div>
            </div>
          </div>
        )}

        {user?.mfa_enabled && (
          <form onSubmit={disableMfa} className="settings-form">
            <p className="settings-lede">
              {t('settings.security.disableLede')}
            </p>
            <div className="field-row">
              <div className="field">
                <label htmlFor="dis-pwd">{t('settings.security.password')}</label>
                <input
                  id="dis-pwd"
                  type="password"
                  value={mfaPwd}
                  onChange={(e) => setMfaPwd(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="dis-totp">{t('settings.security.totpCode')}</label>
                <input
                  id="dis-totp"
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  value={mfaCode}
                  onChange={(e) =>
                    setMfaCode(e.target.value.replace(/\D/g, '').slice(0, 6))
                  }
                  required
                />
              </div>
            </div>
            <div className="settings-actions">
              <button
                type="submit"
                className="btn btn--persimmon"
                disabled={mfaBusy || !mfaPwd || mfaCode.length !== 6}
              >
                {mfaBusy ? t('settings.security.disabling') : t('settings.security.disable2FA')}
              </button>
              {mfaErr && <span className="settings-err">{mfaErr}</span>}
              {mfaMsg && <span className="settings-ok">{mfaMsg}</span>}
            </div>
          </form>
        )}
      </div>

      <RiskDisclaimerBlock user={user} />
    </>
  )
}

/* ============================================================
   RISK DISCLAIMER — visible in Settings → Securitate (C17)
   Mirrors the legal text the user accepts at sign-up (#74 / A4).
   ============================================================ */
function RiskDisclaimerBlock({ user }: { user: User | null }) {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const acceptedAt = user?.terms_accepted_at
    ? new Date(user.terms_accepted_at).toLocaleDateString(locale, {
        day: 'numeric',
        month: 'long',
        year: 'numeric',
      })
    : null

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('settings.security.chapterRisk')}</span>
          <h2>
            {t('settings.security.riskWarnPre')} <em>{t('settings.security.riskWarnEm')}</em>
          </h2>
        </div>
      </div>
      <div className="disclaimer-card">
        <p className="lede">
          <Trans i18nKey="settings.security.riskBody1">
            <strong>risc de pierdere parțială sau totală</strong>
          </Trans>
        </p>
        <p>
          <Trans i18nKey="settings.security.riskBody2">
            <strong>
              nu emite recomandări de investiție personalizate
            </strong>
          </Trans>
        </p>
        <dl className="disclaimer-meta">
          <div>
            <dt>{t('settings.security.acceptanceStatus')}</dt>
            <dd>
              {user?.terms_accepted ? (
                <span className="status-pill status-pill--ok">
                  {t('settings.security.accepted')}{acceptedAt ? ` · ${acceptedAt}` : ''}
                </span>
              ) : (
                <span className="status-pill status-pill--warn">
                  {t('settings.security.notAccepted')}
                </span>
              )}
            </dd>
          </div>
          <div>
            <dt>{t('settings.security.termsVersion')}</dt>
            <dd>{t('settings.security.termsVersionValue')}</dd>
          </div>
        </dl>
      </div>
    </div>
  )
}

/* ============================================================
   SESSIONS
   ============================================================ */
function SessionsSection() {
  const { t, i18n } = useTranslation()
  const sessionsLocale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const { data, status, error, reload } = useFetch(() =>
    accountApi.listSessions(),
  )
  const [busy, setBusy] = useState<number | 'all' | null>(null)
  const [actionErr, setActionErr] = useState<string | null>(null)

  async function revoke(id: number) {
    setBusy(id)
    setActionErr(null)
    try {
      await accountApi.revokeSession(id)
      reload()
    } catch (e) {
      setActionErr(extractApiError(e))
    } finally {
      setBusy(null)
    }
  }

  async function revokeAll() {
    setBusy('all')
    setActionErr(null)
    try {
      await accountApi.revokeAllSessions()
      reload()
    } catch (e) {
      setActionErr(extractApiError(e))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('settings.sessions.chapter')}</span>
          <h2>
            {t('settings.sessions.activePre')} <em>{t('settings.sessions.activeEm')}</em>
          </h2>
        </div>
        {data && data.length > 1 && (
          <div className="right">
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={revokeAll}
              disabled={busy === 'all'}
            >
              {t('settings.sessions.logoutAll')}
            </button>
          </div>
        )}
      </div>

      {actionErr && (
        <p className="settings-err" style={{ marginBottom: 12 }}>
          {actionErr}
        </p>
      )}

      {status === 'loading' && (
        <div className="empty" aria-busy="true">
          <p>{t('settings.sessions.loading')}</p>
        </div>
      )}

      {status === 'error' && (
        <div className="empty">
          <h3>{t('settings.sessions.errorTitle')}</h3>
          <p>
            {error}{' '}
            <button type="button" className="auth-link" onClick={reload}>
              {t('common.retry')}
            </button>
          </p>
        </div>
      )}

      {status === 'success' && data && data.length === 0 && (
        <div className="empty">
          <h3>{t('settings.sessions.noActive')}</h3>
        </div>
      )}

      {status === 'success' && data && data.length > 0 && (
        <ul className="sessions-list">
          {data.map((s) => (
            <li key={s.id}>
              <div className="session-main">
                <strong>{s.user_agent ?? t('settings.sessions.unknownDevice')}</strong>
                <span>
                  {t('settings.sessions.ip')} {s.ip_address ?? '—'} · {t('settings.sessions.lastAccess')}{' '}
                  {new Date(s.last_used_at).toLocaleString(sessionsLocale)}
                </span>
              </div>
              <button
                type="button"
                className="btn btn--ghost btn--sm"
                onClick={() => revoke(s.id)}
                disabled={busy === s.id}
              >
                {t('settings.sessions.revoke')}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/* ============================================================
   NOTIFICATIONS — push enrollment + registered devices
   ============================================================ */
function NotificationsSection() {
  const { t, i18n } = useTranslation()
  const notifLocale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const devicesFetch = useFetch(() => fcmApi.list().catch(() => []), [])
  const devices = devicesFetch.data ?? []

  // Browser feature detection — done at render time, no state needed.
  const supportsNotifications =
    typeof window !== 'undefined' &&
    typeof Notification !== 'undefined' &&
    'serviceWorker' in navigator
  // Firebase web config is split across several VITE_ env vars; we only need
  // to check one to decide whether real FCM enrollment is wired. When the
  // project is provisioned and these are set on Render, the stub disappears
  // and the toggle starts requesting an FCM token instead of just browser
  // permission.
  const firebaseConfigured = Boolean(import.meta.env.VITE_FIREBASE_API_KEY)

  const [permission, setPermission] = useState<NotificationPermission | 'unsupported'>(
    supportsNotifications ? Notification.permission : 'unsupported',
  )
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  async function handleEnable() {
    if (!supportsNotifications) return
    setBusy(true)
    setErr(null)
    try {
      const result = await Notification.requestPermission()
      setPermission(result)
      // When firebaseConfigured is true (post-provisioning), this is where
      // we will: import the Firebase JS SDK lazily, init with
      // VITE_FIREBASE_* env vars, register the service worker
      // (firebase-messaging-sw.js in /public), call getToken({ vapidKey }),
      // and POST it to /notifications/devices via fcmApi.register().
      // For the skeleton release, we just acquire the browser permission so
      // the UX dry-run is usable end-to-end.
    } catch (e) {
      setErr(e instanceof Error ? e.message : t('settings.notifications.permissionError'))
    } finally {
      setBusy(false)
    }
  }

  async function handleRemoveDevice(id: number) {
    if (!confirm(t('settings.notifications.removeDevice'))) return
    setBusy(true)
    setErr(null)
    try {
      await fcmApi.remove(id)
      await devicesFetch.reload()
    } catch (e) {
      setErr(extractApiError(e))
    } finally {
      setBusy(false)
    }
  }

  // ── Render ────────────────────────────────────────────────────────────

  const status: { label: string; tone: 'ok' | 'warn' | 'bad' | 'neutral' } = (() => {
    if (permission === 'unsupported')
      return { label: t('settings.notifications.statusUnsupported'), tone: 'bad' }
    if (permission === 'denied')
      return { label: t('settings.notifications.statusBlocked'), tone: 'bad' }
    if (permission === 'granted')
      return firebaseConfigured
        ? { label: t('settings.notifications.statusActive'), tone: 'ok' }
        : { label: t('settings.notifications.statusPending'), tone: 'warn' }
    return { label: t('settings.notifications.statusDisabled'), tone: 'neutral' }
  })()

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('settings.notifications.chapter')}</span>
          <h2>
            {t('settings.notifications.pushPre')} <em>{t('settings.notifications.pushEm')}</em>
          </h2>
        </div>
        <div className="right">
          <span className={`pill notif-status-pill notif-status-pill--${status.tone}`}>
            {status.label}
          </span>
        </div>
      </div>

      {!firebaseConfigured && (
        <div className="notif-banner">
          <strong>{t('settings.notifications.notConfiguredTitle')}</strong>
          <p>
            <Trans i18nKey="settings.notifications.notConfiguredBody1">
              <code>POST /notifications/devices</code>
              <code>VITE_FIREBASE_API_KEY</code>
              <code>VITE_FIREBASE_PROJECT_ID</code>
              <code>VITE_FIREBASE_MESSAGING_SENDER_ID</code>
              <code>VITE_FIREBASE_APP_ID</code>
              <code>VITE_FIREBASE_VAPID_KEY</code>
            </Trans>
          </p>
          <p className="notif-banner__hint">
            {t('settings.notifications.notConfiguredHint')}
          </p>
        </div>
      )}

      {!supportsNotifications && (
        <div className="notif-banner notif-banner--warn">
          <strong>{t('settings.notifications.unsupportedTitle')}</strong>
          <p>{t('settings.notifications.unsupportedBody')}</p>
        </div>
      )}

      {supportsNotifications && permission === 'denied' && (
        <div className="notif-banner notif-banner--warn">
          <strong>{t('settings.notifications.deniedTitle')}</strong>
          <p>
            {t('settings.notifications.deniedBody')}
          </p>
        </div>
      )}

      <div className="notif-actions">
        <button
          type="button"
          className="btn btn--persimmon btn--sm"
          onClick={handleEnable}
          disabled={
            busy ||
            !supportsNotifications ||
            permission === 'denied' ||
            permission === 'granted'
          }
        >
          {busy
            ? t('settings.notifications.requesting')
            : permission === 'granted'
              ? t('settings.notifications.granted')
              : t('settings.notifications.enable')}
        </button>
      </div>

      {err && (
        <p className="settings-err" style={{ marginTop: 12 }}>
          {err}
        </p>
      )}

      {/* Registered devices list — works against the live backend; will be
          empty until FCM enrollment is wired. */}
      <div className="section-bar" style={{ marginTop: 28 }}>
        <div>
          <span className="kicker">{t('settings.notifications.registeredDevices')}</span>
          <h3>
            {devices.length === 1
              ? t('settings.notifications.deviceCountOne', { count: 1 })
              : t('settings.notifications.deviceCountOther', { count: devices.length })}
          </h3>
        </div>
      </div>

      {devicesFetch.status === 'loading' && <p>{t('settings.notifications.loadingDevices')}</p>}

      {devicesFetch.status === 'success' && devices.length === 0 && (
        <div className="empty">
          <p>
            {t('settings.notifications.noDevices')}
          </p>
        </div>
      )}

      {devices.length > 0 && (
        <table className="dtable">
          <thead>
            <tr>
              <th>{t('settings.notifications.platform')}</th>
              <th>{t('settings.notifications.registeredAt')}</th>
              <th>{t('settings.notifications.lastActive')}</th>
              <th aria-label={t('common.actions')} />
            </tr>
          </thead>
          <tbody>
            {devices.map((d) => (
              <tr key={d.id}>
                <td>{d.platform}</td>
                <td>{new Date(d.created_at).toLocaleString(notifLocale)}</td>
                <td>{new Date(d.last_used_at).toLocaleString(notifLocale)}</td>
                <td className="num">
                  <button
                    type="button"
                    className="auth-link"
                    onClick={() => void handleRemoveDevice(d.id)}
                    disabled={busy}
                  >
                    {t('common.remove')}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

/* ============================================================
   SUBSCRIPTION
   ============================================================ */
function SubscriptionSection() {
  const { t, i18n } = useTranslation()
  const subLocale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const hydrateAuth = useAuthStore((s) => s.hydrate)
  const { premiumMonthly, premiumYearly } = usePlans()

  const subFetch = useFetch(() => subscriptionsApi.me().catch(() => null), [])
  const invoicesFetch = useFetch(() => subscriptionsApi.invoices(1, 5), [])

  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState<null | 'cycle' | 'downgrade'>(null)
  const isPremium = user?.subscription_tier === 'premium'
  const currentCycle = subFetch.data?.billing_cycle as 'monthly' | 'yearly' | undefined
  const targetCycle = currentCycle === 'yearly' ? 'monthly' : 'yearly'
  const nextBilling = subFetch.data?.next_billing_date
    ? new Date(subFetch.data.next_billing_date).toLocaleDateString(subLocale, {
        day: '2-digit',
        month: 'long',
        year: 'numeric',
      })
    : null

  async function handleChangeCycle() {
    if (!currentCycle) return
    setBusy('cycle')
    setErr(null)
    try {
      await subscriptionsApi.changeBillingCycle(targetCycle)
      await subFetch.reload()
      await invoicesFetch.reload()
    } catch (e) {
      setErr(extractApiError(e))
    } finally {
      setBusy(null)
    }
  }

  async function handleDowngrade() {
    if (!confirm(t('settings.subscription.confirmDowngrade'))) return
    setBusy('downgrade')
    setErr(null)
    try {
      await subscriptionsApi.downgrade()
      await subFetch.reload()
      await invoicesFetch.reload()
      // Refresh auth so user.subscription_tier becomes 'free' across the app.
      try {
        await hydrateAuth?.()
      } catch {
        // best-effort; sub fetch already updated
      }
    } catch (e) {
      setErr(extractApiError(e))
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('settings.subscription.chapter')}</span>
            <h2>
              {t('settings.subscription.planPre')} <em>{isPremium ? t('common.premium') : t('common.free')}</em>
            </h2>
          </div>
          <div className="right">
            <span className={`pill ${isPremium ? 'gain' : 'loss'}`}>
              {subFetch.data?.status ?? (isPremium ? t('settings.subscription.statusActive') : t('settings.subscription.statusFree'))}
            </span>
          </div>
        </div>

        <div className="sub-grid">
          <div className="sub-card">
            <div className="kicker">{t('settings.subscription.freeKicker')}</div>
            <h3>{t('settings.subscription.freePrice')}</h3>
            <p className="sub-yearly">{t('settings.subscription.freeSub')}</p>
            <ul>
              <li>{t('settings.subscription.freeF1')}</li>
              <li>{t('settings.subscription.freeF2')}</li>
              <li>{t('settings.subscription.freeF3')}</li>
              <li>{t('settings.subscription.freeF4')}</li>
            </ul>
            {!isPremium && <p className="sub-current">{t('settings.subscription.currentPlan')}</p>}
          </div>

          <div className="sub-card sub-card--premium">
            <div className="kicker">{t('settings.subscription.premiumKicker')}</div>
            <h3>{t('settings.subscription.premiumPerMonth', { amount: fmtMoney(premiumMonthly) })}</h3>
            <p className="sub-yearly">{t('settings.subscription.premiumOrYearly', { amount: fmtMoney(premiumYearly) })}</p>
            <ul>
              <li>{t('settings.subscription.premF1')}</li>
              <li>{t('settings.subscription.premF2')}</li>
              <li>{t('settings.subscription.premF3')}</li>
              <li>{t('settings.subscription.premF4')}</li>
              <li>{t('settings.subscription.premF5')}</li>
            </ul>
            {isPremium ? (
              <>
                <p className="sub-current">
                  {t('settings.subscription.currentPlanCycle')}{' '}
                  <strong>
                    {currentCycle === 'yearly' ? t('settings.subscription.yearly') : currentCycle === 'monthly' ? t('settings.subscription.monthly') : '—'}
                  </strong>
                  {nextBilling && (
                    <>
                      <br />
                      <span className="sub-next-billing">
                        {t('settings.subscription.nextBilling')} {nextBilling}
                      </span>
                    </>
                  )}
                </p>
                <div className="sub-actions">
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm"
                    onClick={handleChangeCycle}
                    disabled={busy !== null || !currentCycle}
                    title={
                      currentCycle === 'yearly'
                        ? t('settings.subscription.switchMonthlyTitle')
                        : t('settings.subscription.switchYearlyTitle')
                    }
                  >
                    {busy === 'cycle'
                      ? t('settings.subscription.switching')
                      : targetCycle === 'yearly'
                        ? t('settings.subscription.switchToYearly', { amount: fmtMoney(premiumYearly) })
                        : t('settings.subscription.switchToMonthly', { amount: fmtMoney(premiumMonthly) })}
                  </button>
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm sub-downgrade"
                    onClick={handleDowngrade}
                    disabled={busy !== null}
                  >
                    {busy === 'downgrade' ? t('settings.subscription.cancelling') : t('settings.subscription.cancelPremium')}
                  </button>
                </div>
              </>
            ) : (
              <div className="sub-actions">
                <button
                  type="button"
                  className="btn btn--primary"
                  onClick={() => navigate('/checkout?plan=monthly')}
                >
                  {t('settings.subscription.ctaMonthly', { amount: fmtMoney(premiumMonthly) })}
                </button>
                <button
                  type="button"
                  className="btn btn--emerald"
                  onClick={() => navigate('/checkout?plan=yearly')}
                >
                  {t('settings.subscription.ctaYearly', { amount: fmtMoney(premiumYearly) })}
                </button>
              </div>
            )}
            {err && (
              <p className="settings-err" style={{ marginTop: 12 }}>
                {err}
              </p>
            )}
          </div>
        </div>
      </div>

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('settings.subscription.chapterBilling')}</span>
            <h2>
              {t('settings.subscription.invoicesPre')} <em>{t('settings.subscription.invoicesEm')}</em>
            </h2>
          </div>
        </div>

        {invoicesFetch.status === 'success' &&
          invoicesFetch.data &&
          invoicesFetch.data.items.length === 0 && (
            <div className="empty">
              <h3>{t('settings.subscription.noInvoices')}</h3>
              <p>{t('settings.subscription.noInvoicesHint')}</p>
            </div>
          )}

        {invoicesFetch.status === 'success' &&
          invoicesFetch.data &&
          invoicesFetch.data.items.length > 0 && (
            <table className="dtable">
              <thead>
                <tr>
                  <th>{t('settings.subscription.invDate')}</th>
                  <th className="num">{t('settings.subscription.invAmount')}</th>
                  <th className="num">{t('settings.subscription.invPdf')}</th>
                </tr>
              </thead>
              <tbody>
                {invoicesFetch.data.items.map((inv) => (
                  <tr key={inv.id}>
                    <td>
                      {new Date(inv.issued_at).toLocaleDateString(subLocale, {
                        day: '2-digit',
                        month: 'short',
                        year: 'numeric',
                      })}
                    </td>
                    <td className="num">{fmtMoney(inv.amount)}</td>
                    <td className="num">
                      {inv.pdf_path ? (
                        <a href={inv.pdf_path} className="auth-link">
                          {t('settings.subscription.download')}
                        </a>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </div>

      {isPremium && <CancelSubscriptionBlock subStatus={subFetch.data?.status ?? 'active'} nextBilling={subFetch.data?.next_billing_date ?? null} />}
    </>
  )
}

/* ── Cancel subscription block ──────────────────────────────── */
/* Cancel-at-period-end flow (POST /subscriptions/cancel): the user keeps
   Premium until the already-paid billing period runs out. This is distinct
   from the immediate downgrade in SubscriptionSection (handleDowngrade →
   subscriptionsApi.downgrade()), which reverts to Free right away. */
const CANCEL_REASONS = [
  { value: 'price', labelKey: 'settings.cancelSub.reasonPrice' },
  { value: 'usability', labelKey: 'settings.cancelSub.reasonUsability' },
  { value: 'no-time', labelKey: 'settings.cancelSub.reasonNoTime' },
  { value: 'missing-feature', labelKey: 'settings.cancelSub.reasonMissingFeature' },
  { value: 'other', labelKey: 'settings.cancelSub.reasonOther' },
]

function CancelSubscriptionBlock({
  subStatus,
  nextBilling,
}: {
  subStatus: string
  nextBilling: string | null
}) {
  const { t, i18n } = useTranslation()
  const dateLocale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const [showModal, setShowModal] = useState(false)
  const [reason, setReason] = useState('price')
  const [comment, setComment] = useState('')
  const [cancelling, setCancelling] = useState(false)
  const [result, setResult] = useState<{ effective_at: string; message: string } | null>(null)
  const [err, setErr] = useState('')
  const modalRef = useRef<HTMLDivElement>(null)
  useFocusTrap(modalRef, showModal, () => setShowModal(false))

  if (subStatus === 'cancelling') {
    return (
      <div className="section-block">
        <div className="cancel-scheduled">
          <strong>{t('settings.cancelSub.scheduledTitle')}</strong>
          {nextBilling && (
            <p>
              {t('settings.cancelSub.scheduledBody', {
                date: new Date(nextBilling).toLocaleDateString(dateLocale),
              })}
            </p>
          )}
        </div>
      </div>
    )
  }

  async function handleCancel() {
    setCancelling(true)
    setErr('')
    try {
      const res = await subscriptionsApi.cancel(reason, comment || undefined)
      setResult(res)
      setShowModal(false)
    } catch (e) {
      setErr(extractApiError(e))
    } finally {
      setCancelling(false)
    }
  }

  if (result) {
    return (
      <div className="section-block">
        <div className="cancel-done">
          <strong>{t('settings.cancelSub.doneTitle')}</strong>
          <p>{result.message}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('settings.cancelSub.chapter')}</span>
          <h2>
            {t('settings.cancelSub.titlePre')} <em>{t('settings.cancelSub.titleEm')}</em>
          </h2>
        </div>
      </div>
      <p className="settings-hint">
        {t('settings.cancelSub.hint')}
      </p>
      <button type="button" className="btn btn--ghost" onClick={() => setShowModal(true)}>
        {t('settings.cancelSub.openBtn')}
      </button>

      {showModal && (
        <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && setShowModal(false)}>
          <div
            className="modal-box"
            ref={modalRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="cancel-sub-title"
          >
            <h3 id="cancel-sub-title">{t('settings.cancelSub.modalTitle')}</h3>
            <p className="settings-hint">{t('settings.cancelSub.modalHint')}</p>
            <div className="cancel-reasons">
              {CANCEL_REASONS.map((r) => (
                <label key={r.value} className="cancel-reason-opt">
                  <input
                    type="radio"
                    name="cancel-reason"
                    value={r.value}
                    checked={reason === r.value}
                    onChange={() => setReason(r.value)}
                  />
                  {t(r.labelKey)}
                </label>
              ))}
            </div>
            <textarea
              placeholder={t('settings.cancelSub.commentPlaceholder')}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              maxLength={1000}
              rows={3}
              className="cancel-comment"
            />
            {err && <p className="settings-err">{err}</p>}
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => setShowModal(false)}
              >
                {t('settings.cancelSub.keepBtn')}
              </button>
              <button
                type="button"
                className="btn btn--danger-solid"
                disabled={cancelling}
                onClick={() => void handleCancel()}
              >
                {cancelling ? t('settings.cancelSub.processing') : t('settings.cancelSub.confirmBtn')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

/* ============================================================
   DANGER ZONE — account deletion
   ============================================================ */
function DangerSection() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const clear = useAuthStore((s) => s.clear)
  const navigate = useNavigate()

  const [confirmed, setConfirmed] = useState(false)
  const [confirmEmail, setConfirmEmail] = useState('')
  const [pwd, setPwd] = useState('')
  const [totp, setTotp] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setErr(null)
    setBusy(true)
    try {
      await accountApi.deleteAccount({
        email: confirmEmail,
        password: pwd,
        totp_code: user?.mfa_enabled ? totp : null,
      })
      clear()
      navigate('/', { replace: true })
    } catch (e) {
      setErr(extractApiError(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="section-block danger-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('settings.danger.chapter')}</span>
          <h2>
            {t('settings.danger.deletePre')} <em>{t('settings.danger.deleteEm')}</em>
          </h2>
        </div>
      </div>

      <div className="settings-form">
        <p className="settings-lede">
          <Trans i18nKey="settings.danger.lede1">
            <strong>30 de zile</strong>
          </Trans>
        </p>
        <p className="settings-lede" style={{ marginTop: 12 }}>
          {t('settings.danger.lede2')}
        </p>

        {!confirmed ? (
          <div className="settings-actions">
            <button
              type="button"
              className="btn btn--persimmon"
              onClick={() => setConfirmed(true)}
            >
              {t('settings.danger.startBtn')}
            </button>
          </div>
        ) : (
          <form onSubmit={submit}>
            <p className="settings-hint" style={{ marginBottom: 16 }}>
              {t('settings.danger.confirmHint')}
            </p>
            <div className="field-row">
              <div className="field">
                <label htmlFor="del-email">{t('settings.danger.accountEmail')}</label>
                <input
                  id="del-email"
                  type="email"
                  value={confirmEmail}
                  onChange={(e) => setConfirmEmail(e.target.value)}
                  autoComplete="username"
                  placeholder={user?.email ?? ''}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="del-pwd">{t('settings.security.password')}</label>
                <input
                  id="del-pwd"
                  type="password"
                  value={pwd}
                  onChange={(e) => setPwd(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </div>
              {user?.mfa_enabled && (
                <div className="field">
                  <label htmlFor="del-totp">{t('settings.security.totpCode')}</label>
                  <input
                    id="del-totp"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    value={totp}
                    onChange={(e) =>
                      setTotp(e.target.value.replace(/\D/g, '').slice(0, 6))
                    }
                    required
                  />
                </div>
              )}
            </div>
            <div className="settings-actions">
              <button
                type="submit"
                className="btn btn--persimmon"
                disabled={
                  busy ||
                  !confirmEmail ||
                  !pwd ||
                  (user?.mfa_enabled === true && totp.length !== 6)
                }
              >
                {busy ? t('settings.danger.processing') : t('settings.danger.confirmDelete')}
              </button>
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => {
                  setConfirmed(false)
                  setConfirmEmail('')
                  setPwd('')
                  setTotp('')
                }}
              >
                {t('common.cancel')}
              </button>
              {err && <span className="settings-err">{err}</span>}
            </div>
          </form>
        )}
      </div>
    </div>
  )
}

export default Settings
