import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import AnimatedCounter from '../components/AnimatedCounter'
import { usePlans } from '../hooks/usePlans'
import { fmtNumber } from '../utils/format'

function Landing() {
  const { t } = useTranslation()
  const { premiumMonthly, premiumYearly } = usePlans()

  useEffect(() => {
    document.body.classList.add('landing-page')
    return () => document.body.classList.remove('landing-page')
  }, [])

  return (
    <div className="landing-page">
      {/* MASTHEAD */}
      <header className="masthead">
        <div className="container">
          <div className="masthead-top">
            <span>{t('landing.topCity')}</span>
            <div className="ticker-tape" aria-label={t('landing.tapeAria')}>
              <span>BET <strong style={{ color: 'var(--ink)' }}>17 842,30</strong> <span className="gain">+0,82%</span></span>
              <span>TLV <strong style={{ color: 'var(--ink)' }}>28,40</strong> <span className="gain">+1,21%</span></span>
              <span>SNP <strong style={{ color: 'var(--ink)' }}>0,612</strong> <span className="loss">−0,33%</span></span>
              <span>H2O <strong style={{ color: 'var(--ink)' }}>12,15</strong> <span className="gain">+0,49%</span></span>
              <span>FP <strong style={{ color: 'var(--ink)' }}>2,084</strong> <span className="loss">−0,12%</span></span>
              <span>EL <strong style={{ color: 'var(--ink)' }}>11,30</strong> <span className="gain">+0,71%</span></span>
            </div>
            <span>{t('landing.topSession')}</span>
          </div>

          <div className="masthead-main">
            <div className="col-left">
              <strong>{t('landing.exchangeName')}</strong>
            </div>
            <h1 className="wordmark">DIPN <span className="amp">&amp;</span> Invest</h1>
            <div className="col-right">
              {t('landing.forInvestors')}<br />
              <strong>{t('landing.yourGen')}</strong>
            </div>
          </div>

          <nav className="masthead-nav" aria-label={t('landing.navAria')}>
            <a href="#" className="nav-wordmark" aria-hidden="true">
              DIPN<span className="amp">&amp;</span>Invest
            </a>
            <ul>
              <li><a href="#features">{t('landing.navPlatform')}</a></li>
              <li><a href="#tiers">{t('landing.navTiers')}</a></li>
              <li><a href="#education">{t('landing.navEducation')}</a></li>
              <li><a href="#about">{t('landing.navAbout')}</a></li>
            </ul>
            <div className="actions">
              <Link to="/login" className="btn" aria-label={t('landing.loginAria')}>
                {t('landing.login')}
              </Link>
              <Link to="/register" className="btn btn--primary" aria-label={t('landing.registerAria')}>
                {t('landing.register')}
              </Link>
            </div>
          </nav>
        </div>
      </header>

      {/* HERO */}
      <section className="hero">
        <div className="container hero-grid">
          <div>
            <div className="hero-eyebrow">
              <span className="dot" aria-hidden="true"></span> {t('landing.heroEyebrow')}
            </div>
            <h1>
              {t('landing.heroH1L1')} <span className="underline">{t('landing.heroH1L4')}</span>{t('landing.heroH1L5')}
            </h1>
            <p className="hero-deck">
              {t('landing.heroDeck')}
            </p>

            <div className="hero-meta">
              <div>
                {t('landing.metaAccounts')}<br />
                <strong><AnimatedCounter target={12480} /></strong>
              </div>
              <div>
                {t('landing.metaSimTrades')}<br />
                <strong><AnimatedCounter target={3.2} decimals={1} suffix="M" /></strong>
              </div>
              <div>
                {t('landing.metaTickers')}<br />
                <strong><AnimatedCounter target={84} /></strong>
              </div>
              <div>
                {t('landing.metaCourses')}<br />
                <strong><AnimatedCounter target={47} suffix="K" /></strong>
              </div>
            </div>

            <div className="hero-cta">
              <Link to="/register" className="btn btn--emerald btn--lg">
                {t('landing.openFreeAcct')}
              </Link>
              <a href="#features" className="btn btn--lg">{t('landing.seePlatform')}</a>
              <span className="note">{t('landing.ctaNote')}</span>
            </div>
          </div>

          <aside className="statsheet" aria-label={t('landing.statsheetAria')}>
            <div className="statsheet-head">
              <span>{t('landing.topMovesToday')}</span>
              <span>14:23</span>
            </div>
            {[
              ['TLV', 'Banca Transilvania', '28,40', '+1,21%', 'gain'],
              ['EL', 'Electrica', '11,30', '+0,71%', 'gain'],
              ['H2O', 'Hidroelectrica', '12,15', '+0,49%', 'gain'],
              ['SNP', 'OMV Petrom', '0,612', '−0,33%', 'loss'],
              ['FP', 'Fondul Proprietatea', '2,084', '−0,12%', 'loss'],
            ].map(([tk, name, p, c, cls]) => (
              <div className="statsheet-row" key={tk}>
                <div>
                  <div className="ticker">{tk}</div>
                  <div className="name">{name}</div>
                </div>
                <div className="price">{p}</div>
                <div className={`change ${cls}`}>{c}</div>
              </div>
            ))}
            <svg className="spark" viewBox="0 0 280 60" preserveAspectRatio="none" aria-hidden="true">
              <path
                d="M0,42 L24,38 L48,44 L72,33 L96,36 L120,28 L144,32 L168,22 L192,26 L216,18 L240,14 L264,16 L280,8"
                fill="none"
                stroke="#0E5C3A"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d="M0,42 L24,38 L48,44 L72,33 L96,36 L120,28 L144,32 L168,22 L192,26 L216,18 L240,14 L264,16 L280,8 L280,60 L0,60 Z"
                fill="rgba(14,92,58,0.08)"
              />
            </svg>
            <div className="statsheet-foot">
              <span>{t('landing.betIndex')}</span>
              <span>{t('landing.betToday')}</span>
            </div>
          </aside>
        </div>
      </section>

      {/* FEATURES */}
      <section className="section" id="features">
        <div className="container">
          <div className="section-header">
            <div>
              <div className="section-kicker">{t('landing.featChapter')}</div>
              <h2>{t('landing.featTitleL1')}<br />{t('landing.featTitleL2Pre')} <em>{t('landing.featTitleL2Em')}</em> {t('landing.featTitleL2Suf')}</h2>
            </div>
          </div>

          <div className="bento">
            <div className="cell feature">
              <div className="num">{t('landing.feat01Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
                <polyline points="3 17 9 11 13 15 21 6" />
                <polyline points="14 6 21 6 21 13" />
              </svg>
              <h3>{t('landing.feat01TitleL1')}<br />{t('landing.feat01TitleL2')}</h3>
              <p>{t('landing.feat01Body')}</p>
              <div className="meta-row">
                <span>{t('landing.feat01Meta')}</span>
                <a href="#tiers" className="arrow-link">{t('landing.feat01Cmp')}</a>
              </div>
            </div>

            <div className="cell wide-3 dark">
              <div className="num">{t('landing.feat02Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
                <rect x="3" y="7" width="18" height="13" rx="1" />
                <path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                <line x1="3" y1="13" x2="21" y2="13" />
              </svg>
              <h3>{t('landing.feat02TitleL1')}<br />{t('landing.feat02TitleL2')}</h3>
              <p>{t('landing.feat02Body')}</p>
            </div>

            <div className="cell wide-3">
              <div className="num">{t('landing.feat03Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" style={{ color: 'var(--emerald)' }}>
                <circle cx="12" cy="12" r="9" />
                <polyline points="12 7 12 12 16 14" />
              </svg>
              <h3>{t('landing.feat03Title')}</h3>
              <p>{t('landing.feat03Body')}</p>
            </div>

            <div className="cell persimmon">
              <div className="num">{t('landing.feat04Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
                <path d="M13.73 21a2 2 0 0 1-3.46 0" />
              </svg>
              <h3>{t('landing.feat04TitleL1')}<br />{t('landing.feat04TitleL2')}</h3>
              <p>{t('landing.feat04Body')}</p>
            </div>

            <div className="cell wide-3">
              <div className="num">{t('landing.feat05Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" style={{ color: 'var(--persimmon)' }}>
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
              </svg>
              <h3>{t('landing.feat05Title')}</h3>
              <p>{t('landing.feat05Body')}</p>
            </div>

            <div className="cell wide-4">
              <div className="num">{t('landing.feat06Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" style={{ color: 'var(--ink)' }}>
                <path d="M5 12h14" />
                <path d="M12 5l7 7-7 7" />
              </svg>
              <h3>{t('landing.feat06Title')}</h3>
              <p>{t('landing.feat06Body')}</p>
            </div>

            <div className="cell wide-4">
              <div className="num">{t('landing.feat07Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" style={{ color: 'var(--emerald)' }}>
                <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" />
                <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" />
              </svg>
              <h3>{t('landing.feat07Title')}</h3>
              <p>{t('landing.feat07Body')}</p>
            </div>

            <div className="cell wide-4 dark">
              <div className="num">{t('landing.feat08Num')}</div>
              <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              </svg>
              <h3>{t('landing.feat08Title')}</h3>
              <p>{t('landing.feat08Body')}</p>
            </div>
          </div>
        </div>
      </section>

      {/* PROOF */}
      <section className="section" style={{ padding: 0 }}>
        <div className="container">
          <div className="proof">
            <div className="proof-item">
              <div className="stat">
                <AnimatedCounter target={15} />
                <span className="unit">min</span>
              </div>
              <div className="label">{t('landing.proof1Label')}</div>
            </div>
            <div className="proof-item">
              <div className="stat">
                <AnimatedCounter target={84} />
              </div>
              <div className="label">{t('landing.proof2Label')}</div>
            </div>
            <div className="proof-item">
              <div className="stat">
                <AnimatedCounter target={100} />
                <span className="unit">K</span>
              </div>
              <div className="label">{t('landing.proof3Label')}</div>
            </div>
            <div className="proof-item">
              <div className="stat">
                <AnimatedCounter target={12} />
                <span className="unit">/12</span>
              </div>
              <div className="label">{t('landing.proof4Label')}</div>
            </div>
          </div>
        </div>
      </section>

      {/* TIERS */}
      <section className="section" id="tiers">
        <div className="container">
          <div className="section-header">
            <div>
              <div className="section-kicker">{t('landing.tiersChapter')}</div>
              <h2>{t('landing.tiersTitleL1')}<br /><em>{t('landing.tiersTitleL2')}</em></h2>
            </div>
          </div>

          <div className="compare">
            <div className="compare-col">
              <div className="tier-tag">{t('landing.freeTag')}</div>
              <h3>Free</h3>
              <div className="price">0 <small>{t('landing.freePerMonth')}</small></div>
              <p style={{ color: 'var(--ink-3)', marginTop: 6 }}>
                {t('landing.freeTagline')}
              </p>
              <ul>
                {[
                  t('landing.freeF1'),
                  t('landing.freeF2'),
                  t('landing.freeF3'),
                  t('landing.freeF4'),
                  t('landing.freeF5'),
                ].map((line) => (
                  <li key={line}>
                    <svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg>
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
              <Link to="/register" className="btn">{t('landing.freeCta')}</Link>
            </div>

            <div className="compare-col premium">
              <div className="tier-tag">{t('landing.premTag')}</div>
              <h3>Premium</h3>
              <div className="price">{fmtNumber(premiumMonthly)} <small>{t('landing.premPriceUnit', { yearly: fmtNumber(premiumYearly) })}</small></div>
              <p style={{ color: 'rgba(245,241,232,0.78)', marginTop: 6 }}>
                {t('landing.premTagline')}
              </p>
              <ul>
                <li><svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg><span><Trans i18nKey="landing.premF1Pre">Date BVB</Trans> <strong>{t('landing.premF1Bold')}</strong>{t('landing.premF1Tail')}</span></li>
                <li><svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg><span>{t('landing.premF2')}</span></li>
                <li><svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg><span>{t('landing.premF3')}</span></li>
                <li><svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg><span>{t('landing.premF4')}</span></li>
                <li><svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg><span>{t('landing.premF5')}</span></li>
                <li><svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12" /></svg><span>{t('landing.premF6')}</span></li>
              </ul>
              <Link to="/register" className="btn">{t('landing.premCta')}</Link>
            </div>
          </div>
        </div>
      </section>

      {/* EDUCATION */}
      <section className="section" id="education" style={{ background: 'var(--paper-2)' }}>
        <div className="container">
          <div className="section-header">
            <div>
              <div className="section-kicker">{t('landing.eduChapter')}</div>
              <h2>{t('landing.eduTitlePre')} <em>{t('landing.eduTitleEm')}</em> {t('landing.eduTitleSuf')}</h2>
            </div>
          </div>

          <div className="education">
            <article>
              <div className="article-no">{t('landing.edu1Num')}</div>
              <h4>{t('landing.edu1Title')}</h4>
              <p>{t('landing.edu1Body')}</p>
              <div className="byline"><span>{t('landing.edu1Time')}</span><span>{t('landing.edu1Tag')}</span></div>
            </article>
            <article>
              <div className="article-no">{t('landing.edu2Num')}</div>
              <h4>{t('landing.edu2Title')}</h4>
              <p>{t('landing.edu2Body')}</p>
              <div className="byline"><span>{t('landing.edu2Time')}</span><span>{t('landing.edu2Tag')}</span></div>
            </article>
            <article>
              <div className="article-no">{t('landing.edu3Num')}</div>
              <h4>{t('landing.edu3Title')}</h4>
              <p>{t('landing.edu3Body')}</p>
              <div className="byline"><span>{t('landing.edu3Time')}</span><span>{t('landing.edu3Tag')}</span></div>
            </article>
          </div>
        </div>
      </section>

      {/* CLOSING CTA */}
      <section className="closer" id="about">
        <div className="container">
          <div className="kicker">{t('landing.aboutKicker')}</div>
          <h2>{t('landing.aboutTitleL1Pre')} <em>{t('landing.aboutTitleL1Em')}</em>,<br />{t('landing.aboutTitleL2')}</h2>
          <p>
            {t('landing.aboutBody')}
          </p>
          <div className="actions">
            <Link to="/register" className="btn btn--emerald btn--lg">
              {t('landing.openFreeAcct')}
            </Link>
            <a href="mailto:contact@dipn-invest.com" className="btn btn--lg">
              {t('landing.writeUs')}
            </a>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section className="faq" id="faq">
        <div className="container">
          <div className="section-header">
            <div>
              <div className="section-kicker">{t('landing.faqChapter')}</div>
              <h2>{t('landing.faqTitlePre')} <em>{t('landing.faqTitleEm')}</em></h2>
            </div>
          </div>

          <div className="faq-list">
            <details>
              <summary>{t('landing.faq1Q')}</summary>
              <p>{t('landing.faq1A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq2Q')}</summary>
              <p>{t('landing.faq2A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq3Q')}</summary>
              <p>{t('landing.faq3A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq4Q')}</summary>
              <p>{t('landing.faq4A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq5Q')}</summary>
              <p>{t('landing.faq5A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq6Q')}</summary>
              <p>{t('landing.faq6A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq7Q')}</summary>
              <p>{t('landing.faq7A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq8Q')}</summary>
              <p>{t('landing.faq8A')}</p>
            </details>
            <details>
              <summary>{t('landing.faq9Q')}</summary>
              <p>{t('landing.faq9A')}</p>
            </details>
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="footer">
        <div className="container">
          <div className="footer-grid">
            <div className="colophon">
              <strong>DIPN Invest</strong>
              {t('landing.footerColophon')}
            </div>
            <div>
              <h5>{t('landing.footerPlatform')}</h5>
              <ul>
                <li><a href="#features">{t('landing.footerFeatures')}</a></li>
                <li><a href="#tiers">{t('landing.footerPlans')}</a></li>
                <li><a href="#education">{t('landing.footerEducation')}</a></li>
                <li><Link to="/register">{t('landing.footerOpenAcct')}</Link></li>
                <li><Link to="/login">{t('landing.footerLogin')}</Link></li>
              </ul>
            </div>
            <div>
              <h5>{t('landing.footerCompany')}</h5>
              <ul>
                <li><a href="#about">{t('landing.footerAbout')}</a></li>
                <li><a href="#faq">{t('landing.footerFaq')}</a></li>
                <li><a href="mailto:contact@dipn-invest.com">{t('landing.footerContact')}</a></li>
                <li><a href="mailto:cariere@dipn-invest.com">{t('landing.footerCareers')}</a></li>
              </ul>
            </div>
            <div>
              <h5>{t('landing.footerLegal')}</h5>
              <ul>
                <li><Link to="/legal#terms">{t('landing.footerTerms')}</Link></li>
                <li><Link to="/legal#privacy">{t('landing.footerPrivacy')}</Link></li>
                <li><Link to="/legal#kyc-aml">{t('landing.footerKyc')}</Link></li>
                <li>
                  <a href="https://www.asfromania.ro" target="_blank" rel="noopener noreferrer">
                    {t('landing.footerAsf')}
                  </a>
                </li>
              </ul>
            </div>
          </div>

          <div className="footer-bottom">
            <span className="seal">{t('landing.footerSeal')}</span>
            <span>{t('landing.footerCopyright')}</span>
          </div>
        </div>
      </footer>
    </div>
  )
}

export default Landing
