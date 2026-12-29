import { useCallback, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../hooks/useFetch'
import { portfolioApi } from '../services/portfolio'
import type { UpcomingDividend } from '../services/portfolio'
import { useAuthStore } from '../store/auth'
import { useTradingMode } from '../store/tradingMode'
import { fmtMoney, fmtNumber, fmtPercent, fmtPrice } from '../utils/format'
import type { PortfolioRisk, SectorSlice, TickerRiskSlice } from '../types/portfolio'

type PerfRange = '1D' | '1W' | '1M' | '3M' | '1Y' | 'ALL'
type PerfMode = 'absolute' | 'percent'

interface PerfPoint { date: string; value: number }

function normalizeSeries(pts: PerfPoint[]): PerfPoint[] {
  if (pts.length < 2) return pts
  const base = pts[0].value
  if (!base) return pts
  return pts.map(p => ({ date: p.date, value: ((p.value - base) / base) * 100 }))
}

function SvgLine({ pts, color, width, height }: { pts: PerfPoint[]; color: string; width: number; height: number }) {
  if (pts.length < 2) return null
  const values = pts.map(p => p.value)
  const minV = Math.min(...values)
  const maxV = Math.max(...values)
  const range = maxV - minV || 1
  const px = (i: number) => (i / (pts.length - 1)) * width
  const py = (v: number) => height - ((v - minV) / range) * height
  const d = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${px(i).toFixed(1)} ${py(p.value).toFixed(1)}`).join(' ')
  return <path d={d} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
}

function PerformanceChart({ isPaper }: { isPaper: boolean }) {
  const { t } = useTranslation()
  const [range, setRange] = useState<PerfRange>('1M')
  const [mode, setMode] = useState<PerfMode>('percent')
  const { data, status } = useFetch(
    () => portfolioApi.performance(isPaper, range, true),
    [isPaper, range],
  )

  const W = 600; const H = 140
  const rawPortfolio = data?.portfolio ?? []
  const rawBenchmark = data?.benchmark ?? []
  const portfolio = mode === 'percent' ? normalizeSeries(rawPortfolio) : rawPortfolio
  const benchmark = mode === 'percent' ? normalizeSeries(rawBenchmark) : rawBenchmark

  return (
    <div className="perf-chart">
      <div className="perf-chart__header">
        <span className="kicker">{t('portfolio.perfKicker')}</span>
        <div className="perf-chart__controls">
          <div className="seg seg--sm">
            {(['1W', '1M', '3M', '1Y', 'ALL'] as PerfRange[]).map(r => (
              <button key={r} type="button" className={range === r ? 'active' : ''} onClick={() => setRange(r)}>{r}</button>
            ))}
          </div>
          <div className="seg seg--sm">
            <button type="button" className={mode === 'percent' ? 'active' : ''} onClick={() => setMode('percent')}>%</button>
            <button type="button" className={mode === 'absolute' ? 'active' : ''} onClick={() => setMode('absolute')}>RON</button>
          </div>
        </div>
      </div>
      {status === 'loading' && <div className="perf-chart__canvas perf-chart__canvas--loading" />}
      {status === 'success' && (
        <svg className="perf-chart__canvas" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
          <SvgLine pts={benchmark} color="var(--text-muted)" width={W} height={H} />
          <SvgLine pts={portfolio} color="var(--emerald)" width={W} height={H} />
        </svg>
      )}
      <div className="perf-chart__legend">
        <span><span className="perf-chart__dot" style={{ background: 'var(--emerald)' }} /> {t('portfolio.perfPortfolio')}</span>
        {rawBenchmark.length > 0 && (
          <span><span className="perf-chart__dot" style={{ background: 'var(--text-muted)' }} /> BET</span>
        )}
      </div>
    </div>
  )
}

// Risk label key map — resolved at render time so i18n switching updates labels.
const RISK_LABEL_KEY: Record<PortfolioRisk['risk_score'], string> = {
  'scăzut': 'portfolio.risk.labelLow',
  'mediu': 'portfolio.risk.labelMed',
  'ridicat': 'portfolio.risk.labelHigh',
  'necunoscut': 'portfolio.risk.labelUnknown',
}

const RISK_CLASS: Record<PortfolioRisk['risk_score'], string> = {
  'scăzut': 'gain',
  'mediu': 'warn',
  'ridicat': 'loss',
  'necunoscut': '',
}

const SECTOR_COLORS = [
  '#2563eb', '#16a34a', '#d97706', '#dc2626', '#7c3aed',
  '#0891b2', '#be185d', '#65a30d', '#ea580c', '#6b7280',
]

function SectorDonut({ slices }: { slices: SectorSlice[] }) {
  const size = 160
  const cx = size / 2
  const cy = size / 2
  const r = 58
  const ir = 34

  const cumPcts = slices.reduce<number[]>((acc, s) => {
    acc.push((acc[acc.length - 1] ?? 0) + s.pct)
    return acc
  }, [])
  const arcs = slices.map((s, i) => {
    const startPct = i === 0 ? 0 : cumPcts[i - 1]
    const endPct = cumPcts[i]
    const start = startPct / 100 * Math.PI * 2 - Math.PI / 2
    const end = endPct / 100 * Math.PI * 2 - Math.PI / 2
    const large = s.pct > 50 ? 1 : 0
    const x1 = cx + r * Math.cos(start)
    const y1 = cy + r * Math.sin(start)
    const x2 = cx + r * Math.cos(end)
    const y2 = cy + r * Math.sin(end)
    const xi1 = cx + ir * Math.cos(start)
    const yi1 = cy + ir * Math.sin(start)
    const xi2 = cx + ir * Math.cos(end)
    const yi2 = cy + ir * Math.sin(end)
    return {
      d: `M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2} L ${xi2} ${yi2} A ${ir} ${ir} 0 ${large} 0 ${xi1} ${yi1} Z`,
      color: SECTOR_COLORS[i % SECTOR_COLORS.length],
      label: s.sector,
      pct: s.pct,
    }
  })

  return (
    <div className="alloc-donut">
      <svg width={size} height={size} aria-hidden="true">
        {arcs.map((a, i) => (
          <path key={i} d={a.d} fill={a.color} />
        ))}
      </svg>
      <ul className="alloc-legend">
        {arcs.map((a, i) => (
          <li key={i}>
            <span className="alloc-swatch" style={{ background: a.color }} />
            <span className="alloc-name">{a.label}</span>
            <span className="alloc-pct">{a.pct.toFixed(1)}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function PerTickerRiskTable({ rows }: { rows: TickerRiskSlice[] }) {
  const { t } = useTranslation()
  return (
    <table className="dtable">
      <thead>
        <tr>
          <th>{t('common.ticker')}</th>
          <th className="num">{t('portfolio.risk.headWeight')}</th>
          <th className="num">{t('portfolio.risk.headVol')}</th>
          <th className="num">{t('portfolio.risk.headBeta')}</th>
          <th className="num">{t('portfolio.risk.headContrib')}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.ticker}>
            <td className="ticker">
              <Link to={`/market/tickers/${r.ticker}`}>{r.ticker}</Link>
            </td>
            <td className="num">{r.weight_pct.toFixed(1)}%</td>
            <td className="num">{r.volatility_annual_pct.toFixed(1)}%</td>
            <td className="num">{r.beta_vs_bet.toFixed(2)}</td>
            <td className="num">
              {r.contribution_pct != null ? `${r.contribution_pct.toFixed(1)}%` : '—'}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Portfolio() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const mode = useTradingMode((s) => s.mode)
  const setMode = useTradingMode((s) => s.setMode)
  const liveApproved = user?.kyc_status === 'approved'
  const isPaper = mode === 'paper'

  const [searchParams, setSearchParams] = useSearchParams()
  const activeTab: 'positions' | 'risc' | 'dividende' =
    searchParams.get('tab') === 'risc'
      ? 'risc'
      : searchParams.get('tab') === 'dividende'
      ? 'dividende'
      : 'positions'
  const setTab = (tab: 'positions' | 'risc' | 'dividende') => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (tab === 'positions') next.delete('tab')
      else next.set('tab', tab)
      return next
    }, { replace: true })
  }

  const fetchSummary = useCallback(() => portfolioApi.summary(isPaper), [isPaper])
  const fetchHoldings = useCallback(() => portfolioApi.holdings(isPaper), [isPaper])
  const fetchRisk = useCallback(() => portfolioApi.risk(isPaper), [isPaper])
  const fetchPaperStats = useCallback(() => portfolioApi.paperStats(), [])
  const fetchUpcoming = useCallback(() => portfolioApi.upcomingDividends(), [])
  const fetchYield = useCallback(() => portfolioApi.annualYield(), [])

  const summary = useFetch(fetchSummary, [isPaper])
  const holdings = useFetch(fetchHoldings, [isPaper])
  const riskFetch = useFetch(fetchRisk, [isPaper])
  const paperStatsFetch = useFetch(fetchPaperStats, [])
  const upcomingFetch = useFetch(fetchUpcoming, [])
  const yieldFetch = useFetch(fetchYield, [])

  async function resetPaper() {
    if (!confirm(t('portfolio.confirmResetPaper'))) return
    try {
      await portfolioApi.resetPaper()
      holdings.reload()
      summary.reload()
    } catch (e) {
      alert(t('portfolio.resetFailed') + (e instanceof Error ? e.message : String(e)))
    }
  }

  const rows = holdings.data ?? []
  const sum = summary.data
  const risk = riskFetch.data
  const hasHoldings = (risk?.holdings_count ?? rows.length) > 0

  return (
    <>
      <div className="crumb">
        <span className="left">
          {t('portfolio.crumbLeft')}{' '}
          {activeTab === 'risc' ? t('portfolio.tabRisk') : activeTab === 'dividende' ? t('portfolio.tabDividends') : t('portfolio.tabPositions')}
        </span>
        <span>{isPaper ? t('common.paper') : t('common.real')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('portfolio.kicker')}</div>
          <h1>
            {t('portfolio.titlePre')} <em>{t('portfolio.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('portfolio.lede')}
          </p>
        </div>
        <div className="meta">
          {isPaper ? t('portfolio.metaVirtual') : t('portfolio.metaReal')}
          <strong>{t('portfolio.metaLabel')}</strong>
        </div>
      </div>

      <div className="portfolio-toolbar">
        <div className="seg" role="tablist" aria-label={t('portfolio.modeAria')}>
          <button
            type="button"
            role="tab"
            aria-selected={isPaper}
            className={isPaper ? 'active' : ''}
            onClick={() => setMode('paper')}
          >
            {t('portfolio.paperTrading')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={!isPaper}
            className={!isPaper ? 'active' : ''}
            onClick={() => setMode('real')}
            disabled={!liveApproved}
            title={liveApproved ? '' : t('portfolio.kycRequired')}
          >
            {t('portfolio.realAccount')}
          </button>
        </div>
        <div className="portfolio-toolbar__actions">
          <Link to="/orders/new" className="btn btn--primary btn--sm">
            {t('portfolio.placeOrder')}
          </Link>
          {isPaper && rows.length > 0 && (
            <button type="button" className="btn btn--ghost btn--sm" onClick={resetPaper}>
              {t('portfolio.resetPaper')}
            </button>
          )}
        </div>
      </div>

      <div className="portfolio-summary">
        <div className="portfolio-stat">
          <span className="kicker">{t('portfolio.statTotalValue')}</span>
          <strong>{sum ? fmtMoney(sum.total_value) : '—'}</strong>
        </div>
        <div className="portfolio-stat">
          <span className="kicker">{t('portfolio.statCost')}</span>
          <strong>{sum ? fmtMoney(sum.total_cost) : '—'}</strong>
        </div>
        <div className="portfolio-stat">
          <span className="kicker">{t('portfolio.statPnlTotal')}</span>
          <strong className={sum && sum.all_time_pnl >= 0 ? 'gain' : 'loss'}>
            {sum ? fmtMoney(sum.all_time_pnl) : '—'}
          </strong>
        </div>
        <div className="portfolio-stat">
          <span className="kicker">{t('portfolio.statPnlPct')}</span>
          <strong className={sum && sum.all_time_pnl_pct >= 0 ? 'gain' : 'loss'}>
            {sum ? fmtPercent(sum.all_time_pnl_pct) : '—'}
          </strong>
        </div>
        {!isPaper && (
          <div className="portfolio-stat">
            <span className="kicker">{t('portfolio.statDivYield12m')}</span>
            <strong className="gain">
              {yieldFetch.data ? `${yieldFetch.data.yield_pct.toFixed(2)}%` : '—'}
            </strong>
          </div>
        )}
      </div>

      <PerformanceChart isPaper={isPaper} />

      {isPaper && paperStatsFetch.data && (
        <div className="paper-stats">
          <div className="paper-stat">
            <span className="kicker">{t('portfolio.paperStats.totalTrades')}</span>
            <strong>{paperStatsFetch.data.total_trades}</strong>
          </div>
          <div className="paper-stat">
            <span className="kicker">{t('portfolio.paperStats.winRate')}</span>
            <strong className={
              paperStatsFetch.data.win_rate != null && paperStatsFetch.data.win_rate >= 50 ? 'gain' : 'loss'
            }>
              {paperStatsFetch.data.win_rate != null
                ? `${paperStatsFetch.data.win_rate.toFixed(1)}%`
                : '—'}
            </strong>
          </div>
          <div className="paper-stat">
            <span className="kicker">{t('portfolio.paperStats.avgGain')}</span>
            <strong className="gain">
              {paperStatsFetch.data.avg_pct_gain != null
                ? `+${paperStatsFetch.data.avg_pct_gain.toFixed(2)}%`
                : '—'}
            </strong>
          </div>
          <div className="paper-stat">
            <span className="kicker">{t('portfolio.paperStats.avgLoss')}</span>
            <strong className="loss">
              {paperStatsFetch.data.avg_pct_loss != null
                ? `${paperStatsFetch.data.avg_pct_loss.toFixed(2)}%`
                : '—'}
            </strong>
          </div>
        </div>
      )}

      {isPaper && paperStatsFetch.data?.conversion_eligible && (
        <div className="conversion-banner">
          <div className="conversion-banner__content">
            <strong className="conversion-banner__title">{t('portfolio.conversionTitle')}</strong>
            <p className="conversion-banner__body">
              {t('portfolio.conversionBody')}
            </p>
          </div>
          <Link to="/orders/new?mode=real" className="btn btn--primary btn--sm">
            {t('portfolio.conversionCta')}
          </Link>
        </div>
      )}

      <div className="seg portfolio-tabs" role="tablist" aria-label={t('portfolio.sectionAria')}>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'positions'}
          aria-controls="portfolio-panel-positions"
          className={activeTab === 'positions' ? 'active' : ''}
          onClick={() => setTab('positions')}
        >
          {t('portfolio.tabPositions')}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'risc'}
          aria-controls="portfolio-panel-risc"
          className={activeTab === 'risc' ? 'active' : ''}
          onClick={() => setTab('risc')}
          disabled={!hasHoldings}
          title={hasHoldings ? '' : t('portfolio.addPositionsRiskTitle')}
        >
          {t('portfolio.tabRisk')}
        </button>
        {!isPaper && (
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'dividende'}
            aria-controls="portfolio-panel-dividende"
            className={activeTab === 'dividende' ? 'active' : ''}
            onClick={() => setTab('dividende')}
          >
            {t('portfolio.tabDividends')}
          </button>
        )}
      </div>

      {activeTab === 'positions' && (
      <div className="section-block" id="portfolio-panel-positions" role="tabpanel">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('portfolio.positions.chapter')}</span>
            <h2>
              {t('portfolio.positions.titlePre')} <em>{t('portfolio.positions.titleEm')}</em>
            </h2>
          </div>
        </div>

        {holdings.status === 'loading' && (
          <div className="empty" aria-busy="true">
            <p>{t('portfolio.positions.loading')}</p>
          </div>
        )}

        {holdings.status === 'error' && (
          <div className="empty">
            <h3>{t('portfolio.positions.errorTitle')}</h3>
            <p>
              {holdings.error}{' '}
              <button type="button" className="auth-link" onClick={holdings.reload}>
                {t('common.retry')}
              </button>
            </p>
          </div>
        )}

        {holdings.status === 'success' && rows.length === 0 && (
          <div className="empty">
            <h3>{isPaper ? t('portfolio.positions.emptyPaperTitle') : t('portfolio.positions.emptyRealTitle')}</h3>
            <p>
              {isPaper ? t('portfolio.positions.emptyPaperBody') : t('portfolio.positions.emptyRealBody')}
            </p>
          </div>
        )}

        {holdings.status === 'success' && rows.length > 0 && (
          <table className="dtable portfolio-table">
            <thead>
              <tr>
                <th>{t('common.ticker')}</th>
                <th className="num">{t('portfolio.positions.headQty')}</th>
                <th className="num">{t('portfolio.positions.headAvgCost')}</th>
                <th className="num">{t('portfolio.positions.headCurPrice')}</th>
                <th className="num">{t('portfolio.positions.headValue')}</th>
                <th className="num">{t('portfolio.positions.headPnlPct')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((h) => (
                <tr key={`${h.ticker}-${h.is_paper}`}>
                  <td className="ticker">
                    <Link to={`/market/tickers/${h.ticker}`}>{h.ticker}</Link>
                  </td>
                  <td className="num">{fmtNumber(h.quantity, 0)}</td>
                  <td className="num">{fmtPrice(h.avg_buy_price)}</td>
                  <td className="num">{fmtPrice(h.current_price)}</td>
                  <td className="num">{fmtMoney(h.value)}</td>
                  <td className={`num ${h.pnl_pct >= 0 ? 'gain' : 'loss'}`}>
                    {fmtPercent(h.pnl_pct)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      )}

      {activeTab === 'risc' && (
        risk && risk.holdings_count > 0 ? (
        <div className="section-block" id="portfolio-panel-risc" role="tabpanel">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('portfolio.risk.chapter')}</span>
              <h2>
                {t('portfolio.risk.titlePre')} <em>{t('portfolio.risk.titleEm')}</em>
              </h2>
            </div>
            <span className={`risk-badge risk-badge--${RISK_CLASS[risk.risk_score]}`}>
              {t(RISK_LABEL_KEY[risk.risk_score])}
            </span>
          </div>

          <dl className="ticker-stats ticker-stats--risk">
            <div>
              <dt>{t('portfolio.risk.volatility')}</dt>
              <dd>
                {risk.volatility_annual_pct != null
                  ? `${risk.volatility_annual_pct.toFixed(1)} %`
                  : '—'}
              </dd>
            </div>
            <div>
              <dt>{t('portfolio.risk.var')}</dt>
              <dd>
                {risk.var_95_1d != null ? fmtMoney(risk.var_95_1d) : '—'}
              </dd>
            </div>
            <div>
              <dt>{t('portfolio.risk.sharpe')}</dt>
              <dd className={risk.sharpe_ratio != null && risk.sharpe_ratio >= 1 ? 'gain' : risk.sharpe_ratio != null && risk.sharpe_ratio < 0 ? 'loss' : ''}>
                {risk.sharpe_ratio != null ? risk.sharpe_ratio.toFixed(2) : '—'}
              </dd>
            </div>
            <div>
              <dt>{t('portfolio.risk.beta')}</dt>
              <dd>{risk.beta != null ? risk.beta.toFixed(2) : '—'}</dd>
            </div>
            <div>
              <dt>{t('portfolio.risk.concentration')}</dt>
              <dd>
                {risk.concentration_hhi != null
                  ? `${(risk.concentration_hhi * 100).toFixed(1)} %`
                  : '—'}
              </dd>
            </div>
            {risk.top_risk_contributor && (
              <div>
                <dt>{t('portfolio.risk.topRisk')}</dt>
                <dd>
                  <Link to={`/market/tickers/${risk.top_risk_contributor}`} className="auth-link">
                    {risk.top_risk_contributor}
                  </Link>
                </dd>
              </div>
            )}
            <div>
              <dt>{t('portfolio.risk.maxDrawdown')}</dt>
              <dd className={risk.max_drawdown_pct != null && risk.max_drawdown_pct > 20 ? 'loss' : ''}>
                {risk.max_drawdown_pct != null ? `${risk.max_drawdown_pct.toFixed(1)} %` : '—'}
              </dd>
            </div>
          </dl>

          {risk.sector_breakdown.length > 0 && (
            <div className="risk-sub-section">
              <h3 className="risk-sub-title">{t('portfolio.risk.sectorAlloc')}</h3>
              <SectorDonut slices={risk.sector_breakdown} />
            </div>
          )}

          {risk.per_ticker_risk.length > 0 && (
            <div className="risk-sub-section">
              <h3 className="risk-sub-title">{t('portfolio.risk.perTicker')}</h3>
              <PerTickerRiskTable rows={risk.per_ticker_risk} />
            </div>
          )}

          <p className="risk-disclaimer">
            {t('portfolio.risk.disclaimer')}
          </p>
        </div>
        ) : (
        <div className="section-block" id="portfolio-panel-risc" role="tabpanel">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('portfolio.risk.chapter')}</span>
              <h2>
                {t('portfolio.risk.titlePre')} <em>{t('portfolio.risk.titleEm')}</em>
              </h2>
            </div>
          </div>
          <div className="empty">
            <h3>{t('portfolio.risk.addPositions')}</h3>
            <p>
              {t('portfolio.risk.addPositionsBody')}
              {' '}
              <Link to="/orders/new" className="auth-link">{t('portfolio.risk.placeOrderLink')}</Link>
              {' '}{t('portfolio.risk.toStart')}
            </p>
          </div>
        </div>
        )
      )}

      {activeTab === 'dividende' && (
        <div className="section-block" id="portfolio-panel-dividende" role="tabpanel">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('portfolio.dividends.chapter')}</span>
              <h2>
                {t('portfolio.dividends.titlePre')} <em>{t('portfolio.dividends.titleEm')}</em>
              </h2>
            </div>
            {yieldFetch.data && (
              <div className="div-yield-badge">
                <span className="kicker">{t('portfolio.dividends.yield12m')}</span>
                <strong className="gain">{yieldFetch.data.yield_pct.toFixed(2)}%</strong>
              </div>
            )}
          </div>

          {upcomingFetch.status === 'loading' && (
            <div className="empty" aria-busy="true"><p>{t('portfolio.dividends.loadingCal')}</p></div>
          )}

          {upcomingFetch.status === 'error' && (
            <div className="empty"><h3>{t('portfolio.dividends.errorTitle')}</h3></div>
          )}

          {upcomingFetch.status === 'success' && (
            <>
              {(upcomingFetch.data ?? []).length === 0 ? (
                <div className="empty">
                  <h3>{t('portfolio.dividends.emptyTitle')}</h3>
                  <p>{t('portfolio.dividends.emptyBody')}</p>
                </div>
              ) : (
                <table className="dtable div-calendar-table">
                  <thead>
                    <tr>
                      <th>{t('common.ticker')}</th>
                      <th className="num">{t('portfolio.dividends.headExDate')}</th>
                      <th className="num">{t('portfolio.dividends.headPayDate')}</th>
                      <th className="num">{t('portfolio.dividends.headPerShare')}</th>
                      <th className="num">{t('portfolio.dividends.headQty')}</th>
                      <th className="num">{t('portfolio.dividends.headEstTotal')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(upcomingFetch.data ?? []).map((d: UpcomingDividend) => (
                      <tr key={`${d.ticker}-${d.ex_dividend_date}`} className={d.quantity_held > 0 ? 'div-row--held' : ''}>
                        <td className="ticker">
                          <Link to={`/market/tickers/${d.ticker}`}>{d.ticker}</Link>
                        </td>
                        <td className="num">{d.ex_dividend_date}</td>
                        <td className="num">{d.payment_date ?? '—'}</td>
                        <td className="num">{fmtPrice(d.amount_per_share)} {d.currency}</td>
                        <td className="num">{d.quantity_held > 0 ? fmtNumber(d.quantity_held, 0) : '—'}</td>
                        <td className={`num ${d.estimated_total > 0 ? 'gain' : ''}`}>
                          {d.estimated_total > 0 ? fmtMoney(d.estimated_total) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {yieldFetch.data && yieldFetch.data.annual_income_ron > 0 && (
                <p className="risk-disclaimer">
                  {t('portfolio.dividends.incomeNote')}{' '}
                  <strong>{fmtMoney(yieldFetch.data.annual_income_ron)}</strong> / {fmtMoney(yieldFetch.data.portfolio_value_ron)}.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </>
  )
}

export default Portfolio
