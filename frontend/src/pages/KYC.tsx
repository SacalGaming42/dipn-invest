import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { kycApi } from '../services/kyc'
import { extractApiError } from '../services/errors'
import {
  ROMANIAN_COUNTIES,
  type KYCDocumentResponse,
  type KYCProfileResponse,
  type KYCStatusResponse,
} from '../types/kyc'

interface KycProps {
  /** When true, render only the body (no crumb / no page-title) — for
   *  embedding inside another shell such as the Settings → KYC tab. */
  embedded?: boolean
}

function KYC({ embedded = false }: KycProps) {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'

  const STATUS_BADGE: Record<string, { labelKey: string; tone: string }> = {
    pending: { labelKey: 'kyc.statusPending', tone: 'neutral' },
    submitted: { labelKey: 'kyc.statusSubmitted', tone: 'warn' },
    approved: { labelKey: 'kyc.statusApproved', tone: 'ok' },
    rejected: { labelKey: 'kyc.statusRejected', tone: 'bad' },
  }

  const [status, setStatus] = useState<KYCStatusResponse | null>(null)
  const [profile, setProfile] = useState<KYCProfileResponse | null>(null)
  const [documents, setDocuments] = useState<KYCDocumentResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [cnp, setCnp] = useState('')
  const [birthDate, setBirthDate] = useState('')
  const [county, setCounty] = useState('B')
  const [profileSubmitting, setProfileSubmitting] = useState(false)
  const [profileSuccess, setProfileSuccess] = useState(false)

  const [idFile, setIdFile] = useState<File | null>(null)
  const [selfieFile, setSelfieFile] = useState<File | null>(null)
  const [submittingDocs, setSubmittingDocs] = useState(false)

  async function loadAll(opts: { autoRestartIfRejected?: boolean } = {}) {
    setLoading(true)
    setError(null)
    try {
      let [statusRes, docsRes] = await Promise.all([
        kycApi.getStatus(),
        kycApi.listDocuments(),
      ])
      if (opts.autoRestartIfRejected && statusRes.kyc_status === 'rejected') {
        try {
          statusRes = await kycApi.restart()
          docsRes = []
        } catch {
          // ignore
        }
      }
      setStatus(statusRes)
      setDocuments(docsRes)
      try {
        const profileRes = await kycApi.getProfile()
        setProfile(profileRes)
      } catch {
        // 404 — no profile yet, that's fine
      }
    } catch (e) {
      setError(extractApiError(e))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadAll({ autoRestartIfRejected: true })
  }, [])

  useEffect(() => {
    if (status?.kyc_status !== 'submitted') return
    const tt = window.setInterval(() => {
      kycApi
        .getStatus()
        .then((s) => {
          setStatus(s)
        })
        .catch(() => undefined)
    }, 4000)
    return () => window.clearInterval(tt)
  }, [status?.kyc_status])

  async function onSubmitProfile(e: FormEvent) {
    e.preventDefault()
    setProfileSubmitting(true)
    setError(null)
    setProfileSuccess(false)
    try {
      const res = await kycApi.submitProfile({
        cnp: cnp.trim(),
        birth_date: birthDate,
        county,
      })
      setProfile(res)
      setProfileSuccess(true)
      setCnp('')
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setProfileSubmitting(false)
    }
  }

  async function onSubmitDocuments() {
    if (!idFile || !selfieFile) return
    setSubmittingDocs(true)
    setError(null)
    try {
      if (status?.kyc_status === 'rejected' || status?.kyc_status === 'submitted') {
        try {
          await kycApi.restart()
        } catch {
          // ignore
        }
      }
      await kycApi.uploadDocument('identity_card', idFile)
      await kycApi.uploadDocument('selfie', selfieFile)
      setIdFile(null)
      setSelfieFile(null)
      await loadAll()
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSubmittingDocs(false)
    }
  }

  const badge = status ? STATUS_BADGE[status.kyc_status] : null
  const hasId = documents.some((d) => d.document_type === 'identity_card')
  const hasSelfie = documents.some((d) => d.document_type === 'selfie')

  return (
    <>
      {!embedded && (
        <>
          <div className="crumb">
            <span className="left">{t('kyc.crumbLeft')}</span>
            <span>{t('kyc.crumbRight')}</span>
          </div>

          <div className="page-title">
            <div>
              <div className="kicker">{t('kyc.kicker')}</div>
              <h1>
                {t('kyc.titlePre')} <em>{t('kyc.titleEm')}</em>
              </h1>
              <p className="lede">
                {t('kyc.lede')}
              </p>
            </div>
            {badge && (
              <div className="meta">
                <span className={`badge badge-${badge.tone}`}>{t(badge.labelKey)}</span>
                <strong>{t('kyc.statusLabel')}</strong>
              </div>
            )}
          </div>
        </>
      )}

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <div className="section-block">
          <p>{t('kyc.loading')}</p>
        </div>
      ) : (
        <>
          {/* Status callout */}
          {status?.kyc_status === 'approved' && (
            <div className="section-block">
              <div className="section-bar">
                <div>
                  <span className="kicker">{t('kyc.approvedKicker')}</span>
                  <h2>{t('kyc.approvedTitle')}</h2>
                </div>
              </div>
              <p>
                {t('kyc.approvedBody')}
              </p>
            </div>
          )}

          {status?.kyc_status === 'rejected' && (
            <div className="section-block">
              <div className="section-bar">
                <div>
                  <span className="kicker">{t('kyc.rejectedKicker')}</span>
                  <h2>{t('kyc.rejectedTitle')}</h2>
                </div>
              </div>
              <p>
                <strong>{t('kyc.reason')}</strong>{' '}
                {status.rejection_reason ?? t('kyc.reasonUnknown')}
              </p>
              <p>
                {t('kyc.rejectedBody')}
              </p>
            </div>
          )}

          {status?.kyc_status === 'submitted' && (
            <div className="section-block">
              <div className="section-bar">
                <div>
                  <span className="kicker">{t('kyc.submittedKicker')}</span>
                  <h2>{t('kyc.submittedTitle')}</h2>
                </div>
              </div>
              <p>
                {t('kyc.submittedBody')}
              </p>
            </div>
          )}

          {/* Step 1: Profile */}
          <div className="section-block">
            <div className="section-bar">
              <div>
                <span className="kicker">{t('kyc.step1')}</span>
                <h2>{t('kyc.fiscalProfile')}</h2>
              </div>
            </div>

            {profile ? (
              <div className="profile-summary">
                <p>
                  <strong>{t('kyc.cnp')}</strong> {profile.cnp_masked}
                </p>
                <p>
                  <strong>{t('kyc.birthDate')}</strong> {profile.birth_date}
                </p>
                <p>
                  <strong>{t('kyc.county')}</strong> {profile.county}
                </p>
                <p className="muted">
                  {t('kyc.updated')} {new Date(profile.updated_at).toLocaleString(locale)}
                </p>
                <p>{t('kyc.resubmitHint')}</p>
              </div>
            ) : null}

            <form onSubmit={onSubmitProfile} className="form-stack">
              <label>
                <span>{t('kyc.cnpLabel')}</span>
                <input
                  type="text"
                  inputMode="numeric"
                  pattern="[1-9][0-9]{12}"
                  maxLength={13}
                  value={cnp}
                  onChange={(e: ChangeEvent<HTMLInputElement>) =>
                    setCnp(e.target.value.replace(/\D/g, ''))
                  }
                  placeholder={profile ? t('kyc.cnpPlaceholderEdit') : '1850101221145'}
                  required={!profile}
                />
              </label>

              <label>
                <span>{t('kyc.birthDateLabel')}</span>
                <input
                  type="date"
                  value={birthDate}
                  onChange={(e) => setBirthDate(e.target.value)}
                  required={!profile}
                />
              </label>

              <label>
                <span>{t('kyc.countyLabel')}</span>
                <select
                  value={county}
                  onChange={(e) => setCounty(e.target.value)}
                  required
                >
                  {ROMANIAN_COUNTIES.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.name} ({c.code})
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="submit"
                className="btn btn--primary"
                disabled={profileSubmitting}
              >
                {profileSubmitting
                  ? t('kyc.saving')
                  : profile
                    ? t('kyc.updateProfile')
                    : t('kyc.saveProfile')}
              </button>

              {profileSuccess && (
                <p className="muted">{t('kyc.profileSaved')}</p>
              )}
            </form>
          </div>

          {/* Step 2: Documents */}
          <div className="section-block">
            <div className="section-bar">
              <div>
                <span className="kicker">{t('kyc.step2')}</span>
                <h2>{t('kyc.documents')}</h2>
              </div>
            </div>

            <p className="lede">
              {t('kyc.docsLede')}
            </p>

            <div className="upload-row">
              <div className="upload-card">
                <h3>
                  {t('kyc.idCardTitle')}{' '}
                  {hasId && !idFile && <span className="badge badge-ok">{t('kyc.uploaded')}</span>}
                </h3>
                <p className="muted">{t('kyc.idCardHint')}</p>
                <label className="file-picker">
                  <input
                    type="file"
                    accept="image/jpeg,image/png,application/pdf"
                    onChange={(e) => setIdFile(e.target.files?.[0] ?? null)}
                  />
                  <span className="file-picker__btn">
                    {idFile ? t('kyc.changeFile') : t('kyc.chooseFile')}
                  </span>
                  <span className="file-picker__name">
                    {idFile?.name ?? t('kyc.noFile')}
                  </span>
                </label>
              </div>

              <div className="upload-card">
                <h3>
                  {t('kyc.selfieTitle')}{' '}
                  {hasSelfie && !selfieFile && <span className="badge badge-ok">{t('kyc.uploaded')}</span>}
                </h3>
                <p className="muted">
                  {t('kyc.selfieHint')}
                </p>
                <label className="file-picker">
                  <input
                    type="file"
                    accept="image/jpeg,image/png"
                    onChange={(e) => setSelfieFile(e.target.files?.[0] ?? null)}
                  />
                  <span className="file-picker__btn">
                    {selfieFile ? t('kyc.changeFile') : t('kyc.chooseFile')}
                  </span>
                  <span className="file-picker__name">
                    {selfieFile?.name ?? t('kyc.noFile')}
                  </span>
                </label>
              </div>
            </div>

            <div className="upload-submit">
              <button
                type="button"
                className="btn btn--primary btn--lg"
                onClick={onSubmitDocuments}
                disabled={!idFile || !selfieFile || submittingDocs}
                title={
                  !idFile || !selfieFile
                    ? t('kyc.chooseBothFirst')
                    : t('kyc.willStartAuto')
                }
              >
                {submittingDocs ? t('kyc.sending') : t('kyc.sendDocs')}
              </button>
              {(!idFile || !selfieFile) && (
                <p className="muted">
                  {t('kyc.needBoth')}
                </p>
              )}
            </div>

            {documents.length > 0 && (
              <div className="docs-history">
                <h3>{t('kyc.submittedDocs')}</h3>
                <ul>
                  {documents.map((d) => (
                    <li key={d.id}>
                      <strong>{d.document_type}</strong> · {d.original_filename}{' '}
                      <span className="muted">
                        ({new Date(d.submitted_at).toLocaleString(locale)})
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </>
      )}
    </>
  )
}

export default KYC
