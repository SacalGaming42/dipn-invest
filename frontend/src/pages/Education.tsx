import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../hooks/useFetch'
import { educationApi } from '../services/education'
import { useAuthStore } from '../store/auth'

function Education() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const { data, status, error, reload } = useFetch(() =>
    educationApi.listModules(),
  )
  const isPremium = user?.subscription_tier === 'premium'

  return (
    <>
      <div className="crumb">
        <span className="left">{t('education.crumbLeft')}</span>
        <span>{t('education.crumbRight')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('education.kicker')}</div>
          <h1>
            {t('education.titlePre')} <em>{t('education.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('education.lede')}
          </p>
        </div>
        <div className="meta">
          {status === 'success' && data ? t('education.modulesMeta', { count: data.length }) : '—'}
          <strong>{isPremium ? t('common.premium') : t('common.free')}</strong>
        </div>
      </div>

      {!isPremium && (
        <div className="section-block edu-upsell">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('education.upsellKicker')}</span>
              <h2>
                {t('education.upsellPre')} <em>{t('education.upsellEm')}</em>
              </h2>
            </div>
            <div className="right">
              <Link to="/settings" className="btn btn--emerald btn--sm">
                {t('education.upgrade')}
              </Link>
            </div>
          </div>
          <p className="settings-lede" style={{ padding: '0 24px 24px' }}>
            {t('education.upsellBody')}
          </p>
        </div>
      )}

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('education.tocKicker')}</span>
            <h2>
              {t('education.tocPre')} <em>{t('education.tocEm')}</em>
            </h2>
          </div>
        </div>

        {status === 'loading' && (
          <div className="empty" aria-busy="true">
            <p>{t('education.loading')}</p>
          </div>
        )}

        {status === 'error' && (
          <div className="empty">
            <h3>{t('education.errorTitle')}</h3>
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
            <h3>{t('education.emptyTitle')}</h3>
            <p>{t('education.emptyBody')}</p>
          </div>
        )}

        {status === 'success' && data && data.length > 0 && (
          <ol className="edu-toc">
            {data.map((mod, idx) => (
              <li key={mod.id}>
                <Link to={`/education/${mod.slug}`} className="edu-toc-item">
                  <span className="edu-num">
                    {String(idx + 1).padStart(2, '0')}
                  </span>
                  <span className="edu-body">
                    <span className="edu-title">{mod.title}</span>
                    <span className="edu-type">
                      {mod.content_type === 'basic' ? t('education.basic') : t('education.premium')}
                    </span>
                  </span>
                  <span className="edu-arrow" aria-hidden>
                    →
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        )}
      </div>
    </>
  )
}

export default Education
