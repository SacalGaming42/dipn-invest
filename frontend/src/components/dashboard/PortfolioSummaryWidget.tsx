import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../../hooks/useFetch'
import { portfolioApi } from '../../services/portfolio'
import { useAuthStore } from '../../store/auth'
import { useIsPaper } from '../../store/tradingMode'
import { fmtMoney, fmtPercent } from '../../utils/format'

function PortfolioSummaryWidget() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const isPaper = useIsPaper()
  const fetcher = useCallback(() => portfolioApi.summary(isPaper), [isPaper])
  const { data, error, status, reload } = useFetch(fetcher, [isPaper])

  const firstName = user?.full_name?.trim().split(/\s+/)[0] ?? null

  function greeting(): string {
    const h = new Date().getHours()
    if (h < 11) return t('dashboard.greetingMorning')
    if (h < 18) return t('dashboard.greetingDay')
    return t('dashboard.greetingEvening')
  }

  return (
    <section className="welcome">
      <div className="welcome-cell greeting">
        <div className="label">{greeting()}</div>
        <h1>
          {t('dashboard.helloPre')} <em>{firstName || t('dashboard.investor')}</em>.
        </h1>
        <p>
          {status === 'loading' && t('dashboard.calculating')}
          {status === 'error' && (
            <>
              {t('dashboard.errorPortfolio')} {error}{' '}
              <button type="button" className="auth-link" onClick={reload}>
                {t('common.retry')}
              </button>
            </>
          )}
          {status === 'success' && data && (
            <>
              {data.total_value > 0
                ? data.day_change_pct >= 0
                  ? t('dashboard.summaryUp', { pct: fmtPercent(data.day_change_pct) })
                  : t('dashboard.summaryDown', { pct: fmtPercent(data.day_change_pct) })
                : t('dashboard.summaryEmpty')}
            </>
          )}
        </p>
      </div>

      <Cell label={t('dashboard.totalPortfolio')} value={data?.total_value} loading={status === 'loading'} />
      <Cell
        label={t('dashboard.totalPnl')}
        value={data?.all_time_pnl}
        delta={data ? `${fmtPercent(data.all_time_pnl_pct)} ${t('dashboard.allTime')}` : undefined}
        deltaPositive={data ? data.all_time_pnl >= 0 : undefined}
        loading={status === 'loading'}
      />
      <Cell
        label={t('dashboard.todayChange')}
        value={data ? data.total_value - data.total_cost : undefined}
        delta={data ? fmtPercent(data.day_change_pct) : undefined}
        deltaPositive={data ? data.day_change_pct >= 0 : undefined}
        loading={status === 'loading'}
      />
    </section>
  )
}

interface CellProps {
  label: string
  value: number | undefined
  delta?: string
  deltaPositive?: boolean
  loading: boolean
}

function Cell({ label, value, delta, deltaPositive, loading }: CellProps) {
  return (
    <div className="welcome-cell">
      <div className="label">{label}</div>
      <div className="figure">
        {loading ? (
          <span className="skel skel-figure" aria-busy="true" />
        ) : value !== undefined ? (
          fmtMoney(value)
        ) : (
          '—'
        )}
      </div>
      {delta && (
        <div className={`delta ${deltaPositive ? 'gain' : 'loss'}`}>{delta}</div>
      )}
    </div>
  )
}

export default PortfolioSummaryWidget
