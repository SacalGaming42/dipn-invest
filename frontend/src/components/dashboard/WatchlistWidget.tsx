import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../../hooks/useFetch'
import { watchlistsApi } from '../../services/watchlists'

function WatchlistWidget() {
  const { t } = useTranslation()
  const { data, error, status, reload } = useFetch(() => watchlistsApi.list())

  // Display the primary watchlist (first by position) on the dashboard.
  const primary = data && data.length > 0 ? data[0] : null

  return (
    <div className="section-block">
      <div className="section-bar">
        <div>
          <span className="kicker">{t('dashboard.watchlist.chapter')}</span>
          <h2>
            {t('dashboard.watchlist.titlePre')} <em>{t('dashboard.watchlist.titleEm')}</em>
          </h2>
        </div>
        <div className="right">
          {primary && <span>{primary.name}</span>}
          <Link to="/watchlist" className="auth-link" style={{ marginLeft: 12 }}>
            {t('dashboard.watchlist.seeAll')}
          </Link>
        </div>
      </div>

      {status === 'loading' && (
        <div className="empty" aria-busy="true">
          <p>{t('dashboard.watchlist.loading')}</p>
        </div>
      )}

      {status === 'error' && (
        <div className="empty">
          <h3>{t('dashboard.watchlist.errorTitle')}</h3>
          <p>
            {error}{' '}
            <button type="button" className="auth-link" onClick={reload}>
              {t('common.retry')}
            </button>
          </p>
        </div>
      )}

      {status === 'success' && !primary && (
        <div className="empty">
          <h3>{t('dashboard.watchlist.noListTitle')}</h3>
          <p>
            {t('dashboard.watchlist.noListBody')}
          </p>
        </div>
      )}

      {status === 'success' && primary && primary.items.length === 0 && (
        <div className="empty">
          <h3>{t('dashboard.watchlist.emptyTitle')}</h3>
          <p>{t('dashboard.watchlist.emptyBody')}</p>
        </div>
      )}

      {status === 'success' && primary && primary.items.length > 0 && (
        <ul className="watchlist-list">
          {primary.items.map((it) => (
            <li key={it.id}>
              <Link className="ticker" to={`/market/tickers/${it.ticker}`}>
                {it.ticker}
              </Link>
              <span className="num" style={{ color: 'var(--ink-4)' }}>—</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default WatchlistWidget
