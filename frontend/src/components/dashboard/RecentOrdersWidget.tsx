import { useTranslation } from 'react-i18next'
import { useFetch } from '../../hooks/useFetch'
import { ordersApi } from '../../services/orders'
import { fmtNumber, fmtPrice, fmtRelativeTime } from '../../utils/format'

function statusClass(s: string): string {
  if (s === 'executed') return 'gain'
  if (s === 'cancelled' || s === 'rejected') return 'loss'
  return 'neutral'
}

function RecentOrdersWidget() {
  const { t } = useTranslation()
  const { data, error, status, reload } = useFetch(() =>
    ordersApi.list({ limit: 5 }),
  )

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('dashboard.orders.chapter')}</span>
          <h2>{t('dashboard.orders.title')}</h2>
        </div>
      </div>

      {status === 'loading' && (
        <div className="empty" aria-busy="true">
          <p>{t('dashboard.orders.loading')}</p>
        </div>
      )}

      {status === 'error' && (
        <div className="empty">
          <h3>{t('dashboard.orders.errorTitle')}</h3>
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
          <h3>{t('dashboard.orders.emptyTitle')}</h3>
          <p>{t('dashboard.orders.emptyBody')}</p>
        </div>
      )}

      {status === 'success' && data && data.length > 0 && (
        <ul className="orders-list">
          {data.slice(0, 5).map((o) => (
            <li key={o.id}>
              <div className="orders-list-main">
                <span className="ticker">{o.ticker}</span>
                <span className={`pill ${o.order_type === 'buy' ? 'gain' : 'loss'}`}>
                  {o.order_type.toUpperCase()}
                </span>
                <span className={`pill ${statusClass(o.status)}`}>{o.status}</span>
              </div>
              <div className="orders-list-meta">
                <span>
                  {fmtNumber(o.quantity, 0)} ×{' '}
                  {o.price !== null ? fmtPrice(o.price) : t('dashboard.orders.market')}
                </span>
                <time>{fmtRelativeTime(o.created_at)}</time>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default RecentOrdersWidget
