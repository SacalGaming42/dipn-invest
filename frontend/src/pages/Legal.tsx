import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'

function Legal() {
  const { t } = useTranslation()
  const { hash } = useLocation()

  useEffect(() => {
    if (!hash) {
      window.scrollTo({ top: 0 })
      return
    }
    const el = document.getElementById(hash.replace('#', ''))
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [hash])

  return (
    <main className="legal-shell">
      <header className="legal-masthead">
        <Link to="/" className="brand">
          DIPN<span className="amp">&amp;</span>Invest
        </Link>
        <nav className="legal-nav" aria-label={t('legal.navAria')}>
          <a href="#terms">{t('legal.navTerms')}</a>
          <a href="#privacy">{t('legal.navPrivacy')}</a>
          <a href="#kyc-aml">{t('legal.navKyc')}</a>
        </nav>
      </header>

      <article className="legal-article">
        <header className="legal-hero">
          <span className="kicker">{t('legal.docsKicker')}</span>
          <h1>
            {t('legal.titlePre')} <em>{t('legal.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('legal.lede')}
          </p>
          <p className="legal-meta">
            {t('legal.meta')}{' '}
            <a href="mailto:contact@dipn-invest.com">contact@dipn-invest.com</a>
          </p>
        </header>

        {/* ========== TERMS ========== */}
        <section id="terms" className="legal-section">
          <span className="kicker">{t('legal.terms.kicker')}</span>
          <h2>
            {t('legal.terms.titlePre')} <em>{t('legal.terms.titleEm')}</em>
          </h2>

          <h3>{t('legal.terms.h1')}</h3>
          <p>
            <Trans i18nKey="legal.terms.p1">
              <em>paper trading</em>
            </Trans>
          </p>

          <h3>{t('legal.terms.h2')}</h3>
          <ul>
            <li>{t('legal.terms.li2a')}</li>
            <li>{t('legal.terms.li2b')}</li>
            <li>{t('legal.terms.li2c')}</li>
            <li>{t('legal.terms.li2d')}</li>
          </ul>

          <h3>{t('legal.terms.h3')}</h3>
          <ul>
            <li>{t('legal.terms.li3a')}</li>
            <li>{t('legal.terms.li3b')}</li>
          </ul>

          <h3>{t('legal.terms.h4')}</h3>
          <p>
            {t('legal.terms.p4')}
          </p>

          <h3>{t('legal.terms.h5')}</h3>
          <p>
            {t('legal.terms.p5')}
          </p>

          <h3>{t('legal.terms.h6')}</h3>
          <p>
            {t('legal.terms.p6')}
          </p>

          <h3>{t('legal.terms.h7')}</h3>
          <p>
            {t('legal.terms.p7')}
          </p>
        </section>

        {/* ========== PRIVACY ========== */}
        <section id="privacy" className="legal-section">
          <span className="kicker">{t('legal.privacy.kicker')}</span>
          <h2>
            {t('legal.privacy.titlePre')} <em>{t('legal.privacy.titleEm')}</em>
          </h2>

          <h3>{t('legal.privacy.h1')}</h3>
          <table className="legal-table">
            <thead>
              <tr>
                <th>{t('legal.privacy.thData')}</th>
                <th>{t('legal.privacy.thWhy')}</th>
                <th>{t('legal.privacy.thHowLong')}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>{t('legal.privacy.rEmail')}</td>
                <td>{t('legal.privacy.rEmailWhy')}</td>
                <td>{t('legal.privacy.rEmailHL')}</td>
              </tr>
              <tr>
                <td>{t('legal.privacy.rName')}</td>
                <td>{t('legal.privacy.rNameWhy')}</td>
                <td>{t('legal.privacy.rNameHL')}</td>
              </tr>
              <tr>
                <td>{t('legal.privacy.rCnp')}</td>
                <td>{t('legal.privacy.rCnpWhy')}</td>
                <td>{t('legal.privacy.rCnpHL')}</td>
              </tr>
              <tr>
                <td>{t('legal.privacy.rDocs')}</td>
                <td>{t('legal.privacy.rDocsWhy')}</td>
                <td>{t('legal.privacy.rDocsHL')}</td>
              </tr>
              <tr>
                <td>{t('legal.privacy.rOrders')}</td>
                <td>{t('legal.privacy.rOrdersWhy')}</td>
                <td>{t('legal.privacy.rOrdersHL')}</td>
              </tr>
              <tr>
                <td>{t('legal.privacy.rIp')}</td>
                <td>{t('legal.privacy.rIpWhy')}</td>
                <td>{t('legal.privacy.rIpHL')}</td>
              </tr>
              <tr>
                <td>{t('legal.privacy.rAi')}</td>
                <td>{t('legal.privacy.rAiWhy')}</td>
                <td>{t('legal.privacy.rAiHL')}</td>
              </tr>
            </tbody>
          </table>

          <h3>{t('legal.privacy.h2')}</h3>
          <p>
            {t('legal.privacy.p2')}
          </p>

          <h3>{t('legal.privacy.h3')}</h3>
          <ul>
            <li>{t('legal.privacy.li3a')}</li>
            <li>{t('legal.privacy.li3b')}</li>
            <li>{t('legal.privacy.li3c')}</li>
            <li>{t('legal.privacy.li3d')}</li>
          </ul>

          <h3>{t('legal.privacy.h4')}</h3>
          <ul>
            <li><Trans i18nKey="legal.privacy.li4a"><strong>Railway</strong></Trans></li>
            <li><Trans i18nKey="legal.privacy.li4b"><strong>Render</strong></Trans></li>
            <li><Trans i18nKey="legal.privacy.li4c"><strong>Resend</strong></Trans></li>
            <li><Trans i18nKey="legal.privacy.li4d"><strong>Google Gemini</strong></Trans></li>
            <li><Trans i18nKey="legal.privacy.li4e"><strong>Stripe</strong></Trans></li>
          </ul>

          <h3>{t('legal.privacy.h5')}</h3>
          <p>
            <Trans i18nKey="legal.privacy.p5">
              <a href="mailto:privacy@dipn-invest.com">privacy@dipn-invest.com</a>
            </Trans>
          </p>

          <h3>{t('legal.privacy.h6')}</h3>
          <ol>
            <li>
              <strong>{t('legal.privacy.li6aBold')}</strong> {t('legal.privacy.li6a')}
            </li>
            <li>
              <strong>{t('legal.privacy.li6bBold')}</strong> {t('legal.privacy.li6b')}
            </li>
            <li>
              <strong>{t('legal.privacy.li6cBold')}</strong> {t('legal.privacy.li6c')}
            </li>
          </ol>
        </section>

        {/* ========== KYC / AML ========== */}
        <section id="kyc-aml" className="legal-section">
          <span className="kicker">{t('legal.kyc.kicker')}</span>
          <h2>
            {t('legal.kyc.titlePre')} <em>{t('legal.kyc.titleEm')}</em>
          </h2>

          <h3>{t('legal.kyc.h1')}</h3>
          <p>
            <Trans i18nKey="legal.kyc.p1">
              <em>Know Your Customer</em>
              <em>Anti-Money Laundering</em>
            </Trans>
          </p>

          <h3>{t('legal.kyc.h2')}</h3>
          <ul>
            <li>{t('legal.kyc.li2a')}</li>
            <li>{t('legal.kyc.li2b')}</li>
            <li>{t('legal.kyc.li2c')}</li>
          </ul>

          <h3>{t('legal.kyc.h3')}</h3>
          <p>
            {t('legal.kyc.p3')}
          </p>

          <h3>{t('legal.kyc.h4')}</h3>
          <ul>
            <li><Trans i18nKey="legal.kyc.li4a"><code>admin</code><code>qa</code></Trans></li>
            <li>{t('legal.kyc.li4b')}</li>
          </ul>

          <h3>{t('legal.kyc.h5')}</h3>
          <p>
            {t('legal.kyc.p5')}
          </p>

          <h3>{t('legal.kyc.h6')}</h3>
          <p>
            <a href="mailto:kyc@dipn-invest.com">kyc@dipn-invest.com</a>
          </p>
        </section>

        <footer className="legal-footer">
          <Link to="/" className="auth-link">
            {t('legal.back')}
          </Link>
        </footer>
      </article>
    </main>
  )
}

export default Legal
