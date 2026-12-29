import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../../hooks/useFetch'
import { portfolioApi } from '../../services/portfolio'
import { useIsPaper } from '../../store/tradingMode'
import { fmtMoney, fmtNumber, fmtPercent, fmtPrice } from '../../utils/format'

function HoldingsWidget() {
  const { t } = useTranslation()
  const isPaper = useIsPaper()
  const fetcher = useCallback(() => portfolioApi.holdings(isPaper), [isPaper])
  const { data, error, status, reload } = useFetch(fetcher, [isPaper])

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('dashboard.holdings.chapter')}</span>
          <h2>
            {t('dashboard.holdings.titlePre')} <em>{t('dashboard.holdings.titleEm')}</em> {t('dashboard.holdings.titleSuffix')}
          </h2>
        </div>
      </div>

      {status === 'loading' && (
        <div className="empty" aria-busy="true">
          <p>{t('dashboard.holdings.loading')}</p>
        </div>
      )}

      {status === 'error' && (
        <div className="empty">
          <h3>{t('dashboard.holdings.errorTitle')}</h3>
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
          <h3>{t('dashboard.holdings.emptyTitle')}</h3>
          <p>{t('dashboard.holdings.emptyBody')}</p>
        </div>
      )}

      {status === 'success' && data && data.length > 0 && (
        <table className="dtable">
          <thead>
            <tr>
              <th>{t('common.ticker')}</th>
              <th className="num">{t('dashboard.holdings.headQty')}</th>
              <th className="num">{t('dashboard.holdings.headAvgCost')}</th>
              <th className="num">{t('dashboard.holdings.headPrice')}</th>
              <th className="num">{t('dashboard.holdings.headValue')}</th>
              <th className="num">{t('dashboard.holdings.headPnl')}</th>
            </tr>
          </thead>
          <tbody>
            {data.map((h) => (
              <tr key={h.ticker}>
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
          <tfoot>
            <tr>
              <td colSpan={4} className="num" style={{ textAlign: 'right' }}>
                {t('dashboard.holdings.total')}
              </td>
              <td className="num">
                {fmtMoney(data.reduce((sum, h) => sum + h.value, 0))}
              </td>
              <td className="num">—</td>
            </tr>
          </tfoot>
        </table>
      )}
    </div>
  )
}

export default HoldingsWidget
