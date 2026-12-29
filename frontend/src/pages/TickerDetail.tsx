import { useCallback, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import Chart, { type ChartMode, type DrawTool } from '../components/Chart'
import InfoTip from '../components/InfoTip'
import { useFetch } from '../hooks/useFetch'
import { api } from '../services/api'
import { marketApi } from '../services/market'
import type { AnalystEstimate, FinancialRow, BalanceSheetRow, CashFlowRow } from '../services/market'
import { fmtMarketCap, fmtNumber, fmtPercent, fmtPrice } from '../utils/format'
import type { RiskScore, Timeframe } from '../types/market'

interface NewsArticle {
  id: number
  title: string
  url: string
  source: string | null
  published_at: string | null
}

function timeAgo(iso: string | null, lang: string): string {
  if (!iso) return ''
  const h = Math.floor((Date.now() - new Date(iso).getTime()) / 3_600_000)
  if (h < 1) return '< 1h'
  if (h < 24) return `${h}h`
  // Day suffix: "z" (zile) in Romanian, "d" (days) in English.
  const daySuffix = lang === 'en' ? 'd' : 'z'
  return `${Math.floor(h / 24)}${daySuffix}`
}

const RISK_COLOR: Record<RiskScore, string> = {
  'scăzut': 'gain',
  'mediu': 'warn',
  'ridicat': 'loss',
  'necunoscut': '',
}

const RISK_LABEL_KEY: Record<RiskScore, string> = {
  'scăzut': 'portfolio.risk.labelLow',
  'mediu': 'portfolio.risk.labelMed',
  'ridicat': 'portfolio.risk.labelHigh',
  'necunoscut': 'portfolio.risk.labelUnknown',
}

function RiskBadge({ score }: { score: RiskScore }) {
  const { t } = useTranslation()
  return (
    <span className={`risk-badge risk-badge--${score === 'necunoscut' ? 'unknown' : RISK_COLOR[score]}`}>
      {t(RISK_LABEL_KEY[score])}
    </span>
  )
}

function AnalystBar({ estimate }: { estimate: AnalystEstimate }) {
  const { t } = useTranslation()
  const total = estimate.buy_count + estimate.hold_count + estimate.sell_count
  if (total === 0) return null
  const buyPct = (estimate.buy_count / total) * 100
  const holdPct = (estimate.hold_count / total) * 100
  const sellPct = (estimate.sell_count / total) * 100
  return (
    <div className="analyst-bar">
      <div className="analyst-bar__track">
        {buyPct > 0 && (
          <div className="analyst-bar__seg analyst-bar__seg--buy" style={{ width: `${buyPct}%` }} title={`${t('tickerDetail.analystBuy')}: ${estimate.buy_count}`} />
        )}
        {holdPct > 0 && (
          <div className="analyst-bar__seg analyst-bar__seg--hold" style={{ width: `${holdPct}%` }} title={`${t('tickerDetail.analystHold')}: ${estimate.hold_count}`} />
        )}
        {sellPct > 0 && (
          <div className="analyst-bar__seg analyst-bar__seg--sell" style={{ width: `${sellPct}%` }} title={`${t('tickerDetail.analystSell')}: ${estimate.sell_count}`} />
        )}
      </div>
      <div className="analyst-bar__labels">
        <span className="gain">{t('tickerDetail.analystBuy')} {estimate.buy_count}</span>
        <span>{t('tickerDetail.analystHold')} {estimate.hold_count}</span>
        <span className="loss">{t('tickerDetail.analystSell')} {estimate.sell_count}</span>
      </div>
    </div>
  )
}

function TickerDetail() {
  const { t, i18n } = useTranslation()
  const params = useParams<{ symbol: string }>()
  const symbol = (params.symbol ?? '').toUpperCase()
  const [timeframe, setTimeframe] = useState<Timeframe>('1M')
  const [chartMode, setChartMode] = useState<ChartMode>('line')
  const [showBB, setShowBB] = useState(false)
  const [drawTool, setDrawTool] = useState<DrawTool>('none')
  const [finPeriod, setFinPeriod] = useState<'annual' | 'quarterly'>('annual')
  const [showFinancials, setShowFinancials] = useState(false)

  const TIMEFRAMES: { value: Timeframe; label: string }[] = [
    { value: '1W', label: t('tickerDetail.tf1W') },
    { value: '1M', label: t('tickerDetail.tf1M') },
    { value: '3M', label: t('tickerDetail.tf3M') },
    { value: '6M', label: t('tickerDetail.tf6M') },
    { value: '1Y', label: t('tickerDetail.tf1Y') },
    { value: 'ALL', label: t('tickerDetail.tfAll') },
  ]

  const { data, error, status, reload } = useFetch(
    () => marketApi.getTicker(symbol, timeframe),
    [symbol, timeframe],
  )

  const { data: riskData } = useFetch(
    () => marketApi.getRisk(symbol),
    [symbol],
  )
  const { data: companyData } = useFetch(
    () => marketApi.getCompany(symbol).catch(() => null),
    [symbol],
  )
  const { data: newsData } = useFetch(
    () =>
      api
        .get<{ items: NewsArticle[] }>('/news', { params: { ticker: symbol, limit: 3 } })
        .then((r) => r.data),
    [symbol],
  )
  // Financials live in a collapsed section that is hidden by default — only
  // hit the API once the user actually expands it.
  const fetchFinancials = useCallback(
    () => (showFinancials ? marketApi.getFinancials(symbol, finPeriod) : Promise.resolve(null)),
    [symbol, finPeriod, showFinancials],
  )
  const { data: finData, status: finStatus } = useFetch(fetchFinancials, [symbol, finPeriod, showFinancials])

  const newsItems: NewsArticle[] = newsData?.items ?? []

  const changeClass = useMemo(() => {
    if (!data) return ''
    return data.change_pct >= 0 ? 'gain' : 'loss'
  }, [data])

  const isDemoData = data?.source === 'mock'

  return (
    <>
      <div className="crumb">
        <span className="left">
          <Link to="/market">{t('tickerDetail.crumbLeft')}</Link>
        </span>
        <span>{symbol}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('tickerDetail.kicker')}</div>
          <h1>
            {data?.name ? (
              <>
                {data.name} <em>{symbol}</em>
              </>
            ) : (
              <em>{symbol}</em>
            )}
          </h1>
          <p className="lede">
            {t('tickerDetail.lede')}
          </p>
        </div>
        <div className="meta">
          {data?.market ?? 'BVB'}
          <strong>{data?.currency ?? 'RON'}</strong>
        </div>
      </div>

      {isDemoData && (
        <div className="demo-banner" role="status">
          <span className="demo-banner__tag">{t('market.demoTag')}</span>
          <span className="demo-banner__text">
            {t('tickerDetail.demoBody')}
          </span>
        </div>
      )}

      <div className="section-block">
        <div className="ticker-summary">
          <div className="ticker-price">
            <span className="kicker">
              <InfoTip hint={t('metric.lastPrice')}>{t('tickerDetail.lastPrice')}</InfoTip>
            </span>
            <strong>{data ? fmtPrice(data.last_price) : '—'}</strong>
            <span className={`change ${changeClass}`}>
              {data ? fmtPercent(data.change_pct) : ''}
            </span>
            <div className="ticker-cta">
              <Link
                to={`/orders/new?ticker=${symbol}&side=buy`}
                className="btn btn--primary is-buy"
              >
                {t('tickerDetail.buy')}
              </Link>
              <Link
                to={`/orders/new?ticker=${symbol}&side=sell`}
                className="btn btn--ghost is-sell"
              >
                {t('tickerDetail.sell')}
              </Link>
            </div>
          </div>
          <dl className="ticker-stats">
            <div>
              <dt><InfoTip hint={t('metric.open')}>{t('tickerDetail.open')}</InfoTip></dt>
              <dd>{data ? fmtPrice(data.open) : '—'}</dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.high')}>{t('tickerDetail.high')}</InfoTip></dt>
              <dd>{data ? fmtPrice(data.high) : '—'}</dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.low')}>{t('tickerDetail.low')}</InfoTip></dt>
              <dd>{data ? fmtPrice(data.low) : '—'}</dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.prevClose')}>{t('tickerDetail.prevClose')}</InfoTip></dt>
              <dd>{data ? fmtPrice(data.close) : '—'}</dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.volume')}>{t('tickerDetail.volume')}</InfoTip></dt>
              <dd>{data ? fmtNumber(data.volume, 0) : '—'}</dd>
            </div>
          </dl>
        </div>
      </div>

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('tickerDetail.chartKicker')}</span>
            <h2>
              {t('tickerDetail.chartTitlePre')} <em>{t('tickerDetail.chartTitleEm')}</em>
            </h2>
          </div>
          <div className="chart-controls">
            <div className="tf-switch" role="tablist" aria-label={t('tickerDetail.chartTypeAria')}>
              <button
                type="button"
                role="tab"
                aria-selected={chartMode === 'line'}
                className={chartMode === 'line' ? 'active' : ''}
                onClick={() => setChartMode('line')}
              >
                {t('tickerDetail.chartLine')}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={chartMode === 'candle'}
                className={chartMode === 'candle' ? 'active' : ''}
                onClick={() => setChartMode('candle')}
              >
                {t('tickerDetail.chartCandle')}
              </button>
            </div>
            <div className="tf-switch" role="tablist" aria-label={t('tickerDetail.intervalAria')}>
              {TIMEFRAMES.map((tf) => (
                <button
                  key={tf.value}
                  type="button"
                  role="tab"
                  aria-selected={timeframe === tf.value}
                  className={timeframe === tf.value ? 'active' : ''}
                  onClick={() => setTimeframe(tf.value)}
                >
                  {tf.label}
                </button>
              ))}
            </div>
            <div className="chart-indicators">
              <button
                type="button"
                className={`chart-indicator-btn${showBB ? ' active' : ''}`}
                onClick={() => setShowBB((b) => !b)}
                title={t('tickerDetail.bbTitle')}
              >
                BB
              </button>
              <button
                type="button"
                className={`chart-indicator-btn${drawTool === 'sr' ? ' active' : ''}`}
                onClick={() => setDrawTool((tool) => (tool === 'sr' ? 'none' : 'sr'))}
                title={t('tickerDetail.drawSrTitle')}
              >
                S/R
              </button>
            </div>
          </div>
        </div>

        {status === 'loading' && (
          <div className="empty" aria-busy="true">
            <p>{t('tickerDetail.loadingChart')}</p>
          </div>
        )}

        {status === 'error' && (
          <div className="empty">
            <h3>{t('tickerDetail.errorTitle', { symbol })}</h3>
            <p>
              {error}{' '}
              <button type="button" className="auth-link" onClick={reload}>
                {t('common.retry')}
              </button>
            </p>
          </div>
        )}

        {status === 'success' && data && data.candles.length === 0 && (
          <div className="empty">
            <h3>{t('tickerDetail.noOhlc', { tf: timeframe })}</h3>
            <p>{t('tickerDetail.tryAnother')}</p>
          </div>
        )}

        {status === 'success' && data && data.candles.length > 0 && (
          <div className="chart-wrap">
            {drawTool === 'sr' && (
              <div className="chart-draw-hint">
                {t('tickerDetail.drawModeHint')}
              </div>
            )}
            <Chart candles={data.candles} mode={chartMode} showBB={showBB} drawTool={drawTool} />
          </div>
        )}
      </div>

      {riskData && (
        <div className="section-block">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('tickerDetail.riskKicker')}</span>
              <h2>
                {t('tickerDetail.riskTitlePre')} <em>{t('tickerDetail.riskTitleEm')}</em>
              </h2>
            </div>
            <RiskBadge score={riskData.risk_score} />
          </div>
          <dl className="ticker-stats ticker-stats--risk">
            <div>
              <dt><InfoTip hint={t('metric.annualVolatility')}>{t('tickerDetail.volAnnual')}</InfoTip></dt>
              <dd>
                {riskData.volatility_annual_pct != null
                  ? `${riskData.volatility_annual_pct.toFixed(1)} %`
                  : '—'}
              </dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.var95')}>{t('tickerDetail.var')}</InfoTip></dt>
              <dd>
                {riskData.var_95_1d != null
                  ? `${fmtPrice(riskData.var_95_1d)} RON`
                  : '—'}
              </dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.maxDrawdown')}>{t('tickerDetail.maxDD')}</InfoTip></dt>
              <dd>
                {riskData.max_drawdown_pct != null
                  ? `${riskData.max_drawdown_pct.toFixed(1)} %`
                  : '—'}
              </dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.beta')}>{t('tickerDetail.beta')}</InfoTip></dt>
              <dd>{riskData.beta != null ? riskData.beta.toFixed(2) : '—'}</dd>
            </div>
            <div>
              <dt><InfoTip hint={t('metric.candlesAnalysed')}>{t('tickerDetail.candlesUsed')}</InfoTip></dt>
              <dd>{riskData.candles_used}</dd>
            </div>
          </dl>
        </div>
      )}

      {companyData && (
        <div className="section-block company-section">
          <div className="section-bar company-bar">
            <div>
              <span className="kicker">{t('tickerDetail.profileKicker')}</span>
              <h2>
                {t('tickerDetail.aboutPre')} <em>{t('tickerDetail.aboutEm')}</em>
              </h2>
              {companyData.industry && (
                <p className="company-industry-line">
                  {companyData.industry}
                  {companyData.sector && (
                    <>
                      <span className="company-dot">·</span>
                      {companyData.sector}
                    </>
                  )}
                </p>
              )}
            </div>
            {companyData.is_ai_generated && (
              <span
                className="company-ai-pill"
                title={t('tickerDetail.aiProfileTitle')}
              >
                <span className="company-ai-pill__dot" aria-hidden="true" />
                {t('tickerDetail.aiProfile')}
              </span>
            )}
          </div>

          <div className="company-keystats">
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.marketCap')}>{t('tickerDetail.marketCap')}</InfoTip>
              </span>
              <span className="company-keystat__value">{fmtMarketCap(companyData.market_cap)}</span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.peRatio')}>P/E</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.pe_ratio != null ? companyData.pe_ratio.toFixed(2).replace('.', ',') : '—'}
              </span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.epsTtm')}>{t('tickerDetail.epsTtm')}</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.eps_ttm != null
                  ? `${companyData.eps_ttm.toFixed(2).replace('.', ',')} RON`
                  : '—'}
              </span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.dividendYield')}>{t('tickerDetail.divYield')}</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.dividend_yield_pct != null
                  ? `${companyData.dividend_yield_pct.toFixed(2).replace('.', ',')} %`
                  : '—'}
              </span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.week52High')}>{t('tickerDetail.week52High')}</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.week_52_high != null ? fmtPrice(companyData.week_52_high) : '—'}
              </span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.week52Low')}>{t('tickerDetail.week52Low')}</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.week_52_low != null ? fmtPrice(companyData.week_52_low) : '—'}
              </span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.avgVolume3m')}>{t('tickerDetail.avgVol3M')}</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.avg_volume_3m != null ? fmtNumber(companyData.avg_volume_3m, 0) : '—'}
              </span>
            </div>
            <div className="company-keystat">
              <span className="company-keystat__label">
                <InfoTip hint={t('metric.betaBet')}>{t('tickerDetail.betaBet')}</InfoTip>
              </span>
              <span className="company-keystat__value">
                {companyData.beta_to_bet != null
                  ? companyData.beta_to_bet.toFixed(2).replace('.', ',')
                  : '—'}
              </span>
            </div>
          </div>

          <div className="company-hero">
            {companyData.description && (
              <div className="company-about">
                <span className="company-eyebrow">{t('tickerDetail.overview')}</span>
                <p className="company-description">{companyData.description}</p>
              </div>
            )}

            <aside className="company-profile-card">
              <span className="company-eyebrow">{t('tickerDetail.identity')}</span>
              <dl className="company-profile-list">
                {companyData.headquarters && (
                  <div>
                    <dt>{t('tickerDetail.headquarters')}</dt>
                    <dd>{companyData.headquarters}</dd>
                  </div>
                )}
                {companyData.founded_year != null && (
                  <div>
                    <dt>{t('tickerDetail.founded')}</dt>
                    <dd>{companyData.founded_year}</dd>
                  </div>
                )}
                {companyData.employees != null && (
                  <div>
                    <dt>{t('tickerDetail.employees')}</dt>
                    <dd>{fmtNumber(companyData.employees, 0)}</dd>
                  </div>
                )}
                {companyData.ceo_name && (
                  <div>
                    <dt>{t('tickerDetail.ceo')}</dt>
                    <dd>{companyData.ceo_name}</dd>
                  </div>
                )}
                {companyData.fiscal_year_end && (
                  <div>
                    <dt>{t('tickerDetail.fiscalYear')}</dt>
                    <dd>{companyData.fiscal_year_end}</dd>
                  </div>
                )}
                {companyData.isin && (
                  <div>
                    <dt>{t('tickerDetail.isin')}</dt>
                    <dd className="company-mono">{companyData.isin}</dd>
                  </div>
                )}
                {companyData.phone && (
                  <div>
                    <dt>{t('tickerDetail.phone')}</dt>
                    <dd className="company-mono">{companyData.phone}</dd>
                  </div>
                )}
              </dl>
            </aside>
          </div>

          {(companyData.shares_outstanding != null ||
            companyData.revenue_ttm != null ||
            companyData.net_income_ttm != null) && (
            <div className="company-financials">
              <span className="company-eyebrow">{t('tickerDetail.financialsLabel')}</span>
              <div className="company-financials-grid">
                {companyData.shares_outstanding != null && (
                  <div className="company-financial">
                    <span className="company-financial__label">{t('tickerDetail.sharesOut')}</span>
                    <span className="company-financial__value">
                      {fmtNumber(companyData.shares_outstanding, 0)}
                    </span>
                  </div>
                )}
                {companyData.revenue_ttm != null && (
                  <div className="company-financial">
                    <span className="company-financial__label">{t('tickerDetail.revenueTtm')}</span>
                    <span className="company-financial__value">
                      {fmtMarketCap(companyData.revenue_ttm)}
                    </span>
                  </div>
                )}
                {companyData.net_income_ttm != null && (
                  <div className="company-financial">
                    <span className="company-financial__label">{t('tickerDetail.netIncomeTtm')}</span>
                    <span className="company-financial__value">
                      {fmtMarketCap(companyData.net_income_ttm)}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="company-links">
            {companyData.website && (
              <a
                href={companyData.website}
                target="_blank"
                rel="noopener noreferrer"
                className="company-link-pill"
              >
                <span className="company-link-pill__arrow" aria-hidden="true">↗</span>
                {t('tickerDetail.officialSite')}
              </a>
            )}
            {companyData.bvb_profile_url && (
              <a
                href={companyData.bvb_profile_url}
                target="_blank"
                rel="noopener noreferrer"
                className="company-link-pill"
              >
                <span className="company-link-pill__arrow" aria-hidden="true">↗</span>
                {t('tickerDetail.bvbProfile')}
              </a>
            )}
            <a
              href={`https://www.bvb.ro/FinancialInstruments/SelectedData/FinancialResults?s=${symbol}`}
              target="_blank"
              rel="noopener noreferrer"
              className="company-link-pill"
              title={t('tickerDetail.financialReportsTitle')}
            >
              <span className="company-link-pill__arrow" aria-hidden="true">↗</span>
              {t('tickerDetail.financialReports')}
            </a>
          </div>
        </div>
      )}

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('tickerDetail.finKicker')}</span>
            <h2>{t('tickerDetail.finTitlePre')} <em>{t('tickerDetail.finTitleEm')}</em></h2>
          </div>
          <div className="fin-controls">
            <div className="tf-switch" role="tablist" aria-label={t('tickerDetail.period')}>
              <button
                type="button"
                role="tab"
                aria-selected={finPeriod === 'annual'}
                className={finPeriod === 'annual' ? 'active' : ''}
                onClick={() => setFinPeriod('annual')}
              >
                {t('tickerDetail.annual')}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={finPeriod === 'quarterly'}
                className={finPeriod === 'quarterly' ? 'active' : ''}
                onClick={() => setFinPeriod('quarterly')}
              >
                {t('tickerDetail.quarterly')}
              </button>
            </div>
            <button
              type="button"
              className="auth-link fin-toggle"
              onClick={() => setShowFinancials((v) => !v)}
            >
              {showFinancials ? t('tickerDetail.hide') : t('tickerDetail.expand')}
            </button>
          </div>
        </div>

        {showFinancials && finStatus === 'loading' && (
          <div className="empty" aria-busy="true"><p>{t('tickerDetail.loadingFin')}</p></div>
        )}

        {showFinancials && finStatus === 'success' && finData && (
          <div className="fin-sections">
            {finData.income_statement.length > 0 && (
              <div className="fin-table-wrap">
                <h3 className="fin-sub-title">{t('tickerDetail.incomeStatement')} <span className="fin-unit">{t('tickerDetail.unitMlnRon')}</span></h3>
                <table className="dtable fin-table">
                  <thead>
                    <tr>
                      <th>{t('tickerDetail.period')}</th>
                      {finData.income_statement.map((r: FinancialRow) => (
                        <th key={r.period} className="num">{r.period}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {(['revenue', 'ebitda', 'net_profit', 'eps'] as const).map((field) => {
                      const LABELS: Record<string, string> = {
                        revenue: t('tickerDetail.revenue'), ebitda: t('tickerDetail.ebitda'),
                        net_profit: t('tickerDetail.netProfit'), eps: t('tickerDetail.epsRon'),
                      }
                      return (
                        <tr key={field}>
                          <td>{LABELS[field]}</td>
                          {finData.income_statement.map((r: FinancialRow) => (
                            <td key={r.period} className="num">
                              {r[field] != null
                                ? field === 'eps'
                                  ? r[field]!.toFixed(3)
                                  : fmtNumber(r[field]!, 0)
                                : '—'}
                            </td>
                          ))}
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {finData.balance_sheet.length > 0 && (
              <div className="fin-table-wrap">
                <h3 className="fin-sub-title">{t('tickerDetail.balanceSheet')} <span className="fin-unit">{t('tickerDetail.unitMlnRon')}</span></h3>
                <table className="dtable fin-table">
                  <thead>
                    <tr>
                      <th>{t('tickerDetail.period')}</th>
                      {finData.balance_sheet.map((r: BalanceSheetRow) => (
                        <th key={r.period} className="num">{r.period}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {(['total_assets', 'total_liabilities', 'equity', 'cash'] as const).map((field) => {
                      const LABELS: Record<string, string> = {
                        total_assets: t('tickerDetail.totalAssets'), total_liabilities: t('tickerDetail.totalLiab'),
                        equity: t('tickerDetail.equity'), cash: t('tickerDetail.cash'),
                      }
                      return (
                        <tr key={field}>
                          <td>{LABELS[field]}</td>
                          {finData.balance_sheet.map((r: BalanceSheetRow) => (
                            <td key={r.period} className="num">
                              {r[field] != null ? fmtNumber(r[field]!, 0) : '—'}
                            </td>
                          ))}
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {finData.cash_flow.length > 0 && (
              <div className="fin-table-wrap">
                <h3 className="fin-sub-title">{t('tickerDetail.cashFlow')} <span className="fin-unit">{t('tickerDetail.unitMlnRon')}</span></h3>
                <table className="dtable fin-table">
                  <thead>
                    <tr>
                      <th>{t('tickerDetail.period')}</th>
                      {finData.cash_flow.map((r: CashFlowRow) => (
                        <th key={r.period} className="num">{r.period}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {(['operating_cf', 'investing_cf', 'financing_cf', 'free_cf'] as const).map((field) => {
                      const LABELS: Record<string, string> = {
                        operating_cf: t('tickerDetail.operCf'), investing_cf: t('tickerDetail.investCf'),
                        financing_cf: t('tickerDetail.finCf'), free_cf: t('tickerDetail.freeCf'),
                      }
                      return (
                        <tr key={field}>
                          <td>{LABELS[field]}</td>
                          {finData.cash_flow.map((r: CashFlowRow) => {
                            const v = r[field]
                            return (
                              <td key={r.period} className={`num ${v != null && v < 0 ? 'loss' : v != null && v > 0 ? 'gain' : ''}`}>
                                {v != null ? fmtNumber(v, 0) : '—'}
                              </td>
                            )
                          })}
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {finData.analyst && (
              <div className="analyst-card">
                <h3 className="fin-sub-title">{t('tickerDetail.analystRec')}</h3>
                <div className="analyst-card__body">
                  <div className="analyst-consensus">
                    <span className="kicker">{t('tickerDetail.consensus')}</span>
                    <strong className={
                      finData.analyst.consensus?.includes('cumpărare') ? 'gain'
                      : finData.analyst.consensus?.includes('vânzare') ? 'loss' : ''
                    }>
                      {finData.analyst.consensus ?? '—'}
                    </strong>
                    {finData.analyst.target_price != null && (
                      <span className="analyst-target">
                        {t('tickerDetail.target')} <strong>{fmtPrice(finData.analyst.target_price)} RON</strong>
                      </span>
                    )}
                  </div>
                  <AnalystBar estimate={finData.analyst} />
                </div>
                {finData.analyst.updated_at && (
                  <p className="analyst-updated">{t('tickerDetail.updated')} {finData.analyst.updated_at}</p>
                )}
              </div>
            )}

            {finData.income_statement.length === 0 && finData.balance_sheet.length === 0 && (
              <div className="empty">
                <h3>{t('tickerDetail.noFinData', { symbol })}</h3>
                <p>{t('tickerDetail.noFinDataBody')}</p>
              </div>
            )}
          </div>
        )}

        {!showFinancials && (
          <p className="fin-preview-hint">
            {t('tickerDetail.finPreview')}{' '}
            <button type="button" className="auth-link" onClick={() => setShowFinancials(true)}>
              {t('tickerDetail.show')}
            </button>
          </p>
        )}
      </div>

      {newsItems.length > 0 && (
        <div className="section-block">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('tickerDetail.newsKicker')}</span>
              <h2>{t('tickerDetail.latestNews')} <em>{symbol}</em></h2>
            </div>
            <Link to={`/news?ticker=${symbol}`} className="auth-link">
              {t('tickerDetail.allNews')}
            </Link>
          </div>
          <div className="news-list news-list--compact">
            {newsItems.map((a) => (
              <article key={a.id} className="news-card news-card--compact">
                <div className="news-card__meta">
                  {a.source && <span className="news-card__source">{a.source}</span>}
                  <span className="news-card__time">{timeAgo(a.published_at, i18n.language)}</span>
                </div>
                <a
                  href={a.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="news-card__title"
                >
                  {a.title}
                </a>
              </article>
            ))}
          </div>
        </div>
      )}
    </>
  )
}

export default TickerDetail
