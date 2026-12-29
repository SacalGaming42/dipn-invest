import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../services/api'
import { ordersApi } from '../services/orders'
import { extractApiError } from '../services/errors'
import { fmtPrice, fmtNumber } from '../utils/format'

interface OrderRow {
  id: number
  ticker: string
  type: 'buy' | 'sell'
  quantity: number
  price: number
  total: number
  is_paper: boolean
  executed_at: string
}

interface DividendRow {
  ticker: string
  amount: number
  received_at: string
}

interface PnlRow {
  ticker: string
  buy_qty: number
  buy_cost: number
  realized_pnl: number
  unrealized_pnl: number
  dividends: number
  total_pnl: number
}

interface ReportData {
  period: { from: string; to: string }
  orders: OrderRow[]
  dividends: DividendRow[]
  pnl_by_ticker: PnlRow[]
  totals: { orders_count: number; dividends_total: number; total_pnl: number }
}

function today(): string {
  return new Date().toISOString().slice(0, 10)
}

function monthAgo(): string {
  const d = new Date()
  d.setMonth(d.getMonth() - 1)
  return d.toISOString().slice(0, 10)
}

function Reports() {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const [from, setFrom] = useState(monthAgo())
  const [to, setTo] = useState(today())
  const [report, setReport] = useState<ReportData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [downloadingPdf, setDownloadingPdf] = useState<number | null>(null)

  async function downloadPdf(orderId: number) {
    setDownloadingPdf(orderId)
    try {
      await ordersApi.downloadConfirmationPdf(orderId)
    } catch {
      // silent — browser already shows a download error if it fails
    } finally {
      setDownloadingPdf(null)
    }
  }

  async function generate() {
    setLoading(true)
    setError(null)
    try {
      const res = await api.get<ReportData>('/reports/activity', {
        params: { from, to, format: 'json' },
      })
      setReport(res.data)
    } catch (e) {
      setError(extractApiError(e))
    } finally {
      setLoading(false)
    }
  }

  function downloadCsv() {
    const url = `/api/v1/reports/activity?from=${from}&to=${to}&format=csv`
    window.open(url, '_blank')
  }

  return (
    <>
      <div className="crumb">
        <span className="left">{t('reports.crumbLeft')}</span>
        <span>{t('reports.crumbRight')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('reports.kicker')}</div>
          <h1>
            {t('reports.titlePre')} <em>{t('reports.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('reports.lede')}
          </p>
        </div>
      </div>

      <div className="section-block">
        <div className="section-bar">
          <div>
            <span className="kicker">{t('reports.periodKicker')}</span>
            <h2>{t('reports.generateTitlePre')} <em>{t('reports.generateTitleEm')}</em></h2>
          </div>
        </div>

        <div className="reports-form">
          <label>
            <span>{t('reports.from')}</span>
            <input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
          </label>
          <label>
            <span>{t('reports.to')}</span>
            <input type="date" value={to} min={from} max={today()} onChange={(e) => setTo(e.target.value)} />
          </label>
          <button
            type="button"
            className="btn-primary"
            onClick={generate}
            disabled={loading}
          >
            {loading ? t('reports.generating') : t('reports.generate')}
          </button>
          {report && (
            <button type="button" className="btn-secondary" onClick={downloadCsv}>
              {t('reports.downloadCsv')}
            </button>
          )}
        </div>

        {error && (
          <div className="empty">
            <p>{error}</p>
          </div>
        )}
      </div>

      {report && (
        <>
          {/* Totals */}
          <div className="section-block">
            <div className="section-bar">
              <div>
                <span className="kicker">{t('reports.summaryKicker')}</span>
                <h2>{t('reports.summaryTitlePre')} <em>{report.period.from} — {report.period.to}</em></h2>
              </div>
            </div>
            <div className="reports-summary">
              <div className="reports-stat">
                <span className="reports-stat__label">{t('reports.ordersExec')}</span>
                <span className="reports-stat__value">{report.totals.orders_count}</span>
              </div>
              <div className="reports-stat">
                <span className="reports-stat__label">{t('reports.divReceived')}</span>
                <span className="reports-stat__value">{fmtPrice(report.totals.dividends_total)} RON</span>
              </div>
              <div className="reports-stat">
                <span className="reports-stat__label">{t('reports.pnlTotal')}</span>
                <span className={`reports-stat__value ${report.totals.total_pnl >= 0 ? 'gain' : 'loss'}`}>
                  {report.totals.total_pnl >= 0 ? '+' : ''}{fmtPrice(report.totals.total_pnl)} RON
                </span>
              </div>
            </div>
          </div>

          {/* P&L per ticker */}
          {report.pnl_by_ticker.length > 0 && (
            <div className="section-block">
              <div className="section-bar">
                <div>
                  <span className="kicker">{t('reports.perfKicker')}</span>
                  <h2>{t('reports.pnlTitlePre')} <em>{t('reports.pnlTitleEm')}</em></h2>
                </div>
              </div>
              <table className="dtable">
                <thead>
                  <tr>
                    <th>{t('common.ticker')}</th>
                    <th className="num">{t('common.quantity')}</th>
                    <th className="num">{t('reports.headTotalCost')}</th>
                    <th className="num">{t('reports.headPnlRealized')}</th>
                    <th className="num">{t('reports.headPnlUnrealized')}</th>
                    <th className="num">{t('reports.headDividends')}</th>
                    <th className="num">{t('reports.headPnlTotal')}</th>
                  </tr>
                </thead>
                <tbody>
                  {report.pnl_by_ticker.map((r) => (
                    <tr key={r.ticker}>
                      <td className="ticker">{r.ticker}</td>
                      <td className="num">{fmtNumber(r.buy_qty, 0)}</td>
                      <td className="num">{fmtPrice(r.buy_cost)} RON</td>
                      <td className={`num ${r.realized_pnl >= 0 ? 'gain' : 'loss'}`}>
                        {r.realized_pnl >= 0 ? '+' : ''}{fmtPrice(r.realized_pnl)}
                      </td>
                      <td className={`num ${r.unrealized_pnl >= 0 ? 'gain' : 'loss'}`}>
                        {r.unrealized_pnl >= 0 ? '+' : ''}{fmtPrice(r.unrealized_pnl)}
                      </td>
                      <td className="num gain">{r.dividends > 0 ? `+${fmtPrice(r.dividends)}` : '—'}</td>
                      <td className={`num ${r.total_pnl >= 0 ? 'gain' : 'loss'}`}>
                        <strong>{r.total_pnl >= 0 ? '+' : ''}{fmtPrice(r.total_pnl)}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Orders */}
          {report.orders.length > 0 && (
            <div className="section-block">
              <div className="section-bar">
                <div>
                  <span className="kicker">{t('reports.txKicker')}</span>
                  <h2>{t('reports.ordersTitlePre')} <em>{t('reports.ordersTitleEm')}</em></h2>
                </div>
              </div>
              <table className="dtable">
                <thead>
                  <tr>
                    <th>{t('common.date')}</th>
                    <th>{t('common.ticker')}</th>
                    <th>{t('reports.headType')}</th>
                    <th className="num">{t('common.quantity')}</th>
                    <th className="num">{t('market.headPriceRon')}</th>
                    <th className="num">{t('reports.headTotalRon')}</th>
                    <th>{t('reports.headAccount')}</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {report.orders.map((o) => (
                    <tr key={o.id}>
                      <td>{new Date(o.executed_at).toLocaleDateString(locale)}</td>
                      <td className="ticker">{o.ticker}</td>
                      <td className={o.type === 'buy' ? 'gain' : 'loss'}>
                        {o.type === 'buy' ? t('reports.buy') : t('reports.sell')}
                      </td>
                      <td className="num">{fmtNumber(o.quantity, 0)}</td>
                      <td className="num">{fmtPrice(o.price)}</td>
                      <td className="num">{fmtPrice(o.total)}</td>
                      <td>{o.is_paper ? t('common.paper') : t('common.real')}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          onClick={() => downloadPdf(o.id)}
                          disabled={downloadingPdf === o.id}
                          title="Descarcă confirmare PDF (MiFID II)"
                        >
                          {downloadingPdf === o.id ? '…' : 'PDF'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Dividends */}
          {report.dividends.length > 0 && (
            <div className="section-block">
              <div className="section-bar">
                <div>
                  <span className="kicker">{t('reports.incomeKicker')}</span>
                  <h2>{t('reports.divTitlePre')} <em>{t('reports.divTitleEm')}</em></h2>
                </div>
              </div>
              <table className="dtable">
                <thead>
                  <tr>
                    <th>{t('common.date')}</th>
                    <th>{t('common.ticker')}</th>
                    <th className="num">{t('reports.headAmount')}</th>
                  </tr>
                </thead>
                <tbody>
                  {report.dividends.map((d, i) => (
                    <tr key={i}>
                      <td>{new Date(d.received_at).toLocaleDateString(locale)}</td>
                      <td className="ticker">{d.ticker}</td>
                      <td className="num gain">+{fmtPrice(d.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {report.orders.length === 0 && report.dividends.length === 0 && (
            <div className="section-block">
              <div className="empty">
                <h3>{t('reports.noActivityTitle')}</h3>
                <p>{t('reports.noActivityBody')}</p>
              </div>
            </div>
          )}
        </>
      )}
    </>
  )
}

export default Reports
