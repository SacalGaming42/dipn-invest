import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import Chart from '../Chart'
import { useFetch } from '../../hooks/useFetch'
import { marketApi } from '../../services/market'
import { fmtPercent } from '../../utils/format'
import type { Timeframe } from '../../types/market'

// Dashboard live chart tracks the BET index, not a single ticker. BET is
// the BVB headline blue-chip index; the backend synthesises it from a
// 13-stock basket. Reading "the whole market" at a glance is more useful
// to a retail user than a single share price.
const FEATURED_INDEX = 'BET' as const

// Format an index value as points (no currency suffix, comma decimal,
// thin space thousands separator). Distinct from RON prices because BET
// numbers run in the 10k-20k range and look weird with the price helper.
function fmtIndexPoints(value: number): string {
  return value.toLocaleString('ro-RO', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
}

function LiveChartWidget() {
  const { t } = useTranslation()
  const [timeframe, setTimeframe] = useState<Timeframe>('1M')
  const fetchIndex = useCallback(
    () => marketApi.getIndex(FEATURED_INDEX, timeframe),
    [timeframe],
  )
  const { data, status, error, reload } = useFetch(fetchIndex, [timeframe])

  const changeClass = data && data.change_pct >= 0 ? 'gain' : 'loss'

  const TIMEFRAMES: { value: Timeframe; label: string }[] = [
    { value: '1W', label: t('tickerDetail.tf1W') },
    { value: '1M', label: t('tickerDetail.tf1M') },
    { value: '3M', label: t('tickerDetail.tf3M') },
    { value: '1Y', label: t('tickerDetail.tf1Y') },
  ]

  return (
    <div className="section-block dashboard-live-chart">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('dashboard.live.chapter')}</span>
          <h2>
            {t('dashboard.live.indexPre')} <em>BET</em>
          </h2>
          {data && (
            <p className="dashboard-live-chart__quote">
              <strong>{fmtIndexPoints(data.last_price)} pct</strong>{' '}
              <span className={changeClass}>{fmtPercent(data.change_pct)}</span>
              {data.source === 'synthetic' && (
                <span
                  className="dashboard-live-chart__demo"
                  title={t('dashboard.live.syntheticTitle')}
                >
                  {t('dashboard.live.synthetic')}
                </span>
              )}
            </p>
          )}
        </div>
        <div className="dashboard-live-chart__actions">
          <div className="tf-switch" role="tablist" aria-label={t('dashboard.live.interval')}>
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
          <Link to="/market" className="btn btn--ghost btn--sm">
            {t('dashboard.live.allCompanies')}
          </Link>
        </div>
      </div>

      {status === 'loading' && (
        <div className="empty" aria-busy="true">
          <p>{t('dashboard.live.loadingChart')}</p>
        </div>
      )}

      {status === 'error' && (
        <div className="empty">
          <h3>{t('dashboard.live.errorQuotes')}</h3>
          <p>
            {error}{' '}
            <button type="button" className="auth-link" onClick={reload}>
              {t('common.retry')}
            </button>
          </p>
        </div>
      )}

      {status === 'success' && data && data.candles.length > 0 && (
        <div className="chart-wrap dashboard-live-chart__chart">
          <Chart candles={data.candles} height={280} />
        </div>
      )}

      {status === 'success' && data && data.candles.length === 0 && (
        <div className="empty">
          <h3>{t('dashboard.live.noOhlc', { tf: timeframe })}</h3>
          <p>{t('dashboard.live.tryAnother')}</p>
        </div>
      )}
    </div>
  )
}

export default LiveChartWidget
