import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import { useFetch } from '../hooks/useFetch'
import { marketApi } from '../services/market'
import { fmtNumber, fmtPercent, fmtPrice } from '../utils/format'
import type { Quote } from '../types/market'

type SortKey = 'ticker' | 'name' | 'last_price' | 'change_pct' | 'volume'
type SortDir = 'asc' | 'desc'
type Tab = 'quotes' | 'indices' | 'movers'

interface IndexItem {
  symbol: string
  name: string
  value: number
  change_pct: number
  ytd_pct: number
}

interface MoversData {
  direction: string
  items: Quote[]
}

function Market() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<Tab>('quotes')
  const [moversDir, setMoversDir] = useState<'up' | 'down'>('up')
  const { data, error, status, reload } = useFetch(() => marketApi.listTickers())
  const { data: indicesData } = useFetch(() => marketApi.listIndices(), [])
  const { data: moversData } = useFetch(
    () => marketApi.getMovers(moversDir, 5),
    [moversDir],
  )

  const [query, setQuery] = useState('')
  const [sortKey, setSortKey] = useState<SortKey>('ticker')
  const [sortDir, setSortDir] = useState<SortDir>('asc')

  const tickers: Quote[] = data?.items ?? []
  const isDemoData = tickers.length > 0 && tickers.some((t) => t.source === 'mock')

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    const filtered = q
      ? tickers.filter(
          (t) =>
            t.ticker.toLowerCase().includes(q) ||
            t.name.toLowerCase().includes(q),
        )
      : tickers
    const sorted = [...filtered].sort((a, b) => {
      const av = a[sortKey]
      const bv = b[sortKey]
      const cmp =
        typeof av === 'number' && typeof bv === 'number'
          ? av - bv
          : String(av).localeCompare(String(bv), 'ro')
      return sortDir === 'asc' ? cmp : -cmp
    })
    return sorted
  }, [tickers, query, sortKey, sortDir])

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir(key === 'ticker' || key === 'name' ? 'asc' : 'desc')
    }
  }

  function sortIndicator(key: SortKey) {
    if (sortKey !== key) return ''
    return sortDir === 'asc' ? ' ▲' : ' ▼'
  }

  const indices: IndexItem[] = (indicesData as { items?: IndexItem[] } | undefined)?.items ?? []
  const movers: Quote[] = (moversData as MoversData)?.items ?? []

  return (
    <>
      <div className="crumb">
        <span className="left">{t('market.crumbLeft')}</span>
        <span>{t('market.crumbRight')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('market.kicker')}</div>
          <h1>
            {t('market.titlePre')} <em>{t('market.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('market.lede')}
          </p>
        </div>
        <div className="meta">
          {status === 'success' ? `${tickers.length}` : '—'}
          <strong>{t('market.metaLabel')}</strong>
        </div>
      </div>

      {isDemoData && (
        <div className="demo-banner" role="status">
          <span className="demo-banner__tag">{t('market.demoTag')}</span>
          <span className="demo-banner__text">
            <Trans i18nKey="market.demoBody">
              <code>DEMO_MODE</code>
            </Trans>
          </span>
        </div>
      )}

      {/* Tab navigation */}
      <div className="market-tabs">
        <button
          type="button"
          className={`market-tab${tab === 'quotes' ? ' market-tab--active' : ''}`}
          onClick={() => setTab('quotes')}
        >
          {t('market.tabQuotes')}
        </button>
        <button
          type="button"
          className={`market-tab${tab === 'indices' ? ' market-tab--active' : ''}`}
          onClick={() => setTab('indices')}
        >
          {t('market.tabIndices')}
        </button>
        <button
          type="button"
          className={`market-tab${tab === 'movers' ? ' market-tab--active' : ''}`}
          onClick={() => setTab('movers')}
        >
          {t('market.tabMovers')}
        </button>
      </div>

      {/* ── Quotes tab ── */}
      {tab === 'quotes' && (
        <div className="section-block">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('market.quotesKicker')}</span>
              <h2>
                {t('market.quotesTitlePre')} <em>{t('market.quotesTitleEm')}</em>
              </h2>
            </div>
            <div className="market-search">
              <label className="sr-only" htmlFor="market-q">
                {t('market.searchAria')}
              </label>
              <input
                id="market-q"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t('market.searchPlaceholder')}
                autoComplete="off"
              />
            </div>
          </div>

          {status === 'loading' && (
            <div className="empty" aria-busy="true"><p>{t('market.loadingQuotes')}</p></div>
          )}
          {status === 'error' && (
            <div className="empty">
              <h3>{t('market.errorTitle')}</h3>
              <p>{error}{' '}<button type="button" className="auth-link" onClick={reload}>{t('common.retry')}</button></p>
            </div>
          )}
          {status === 'success' && tickers.length === 0 && (
            <div className="empty"><h3>{t('market.noTickers')}</h3></div>
          )}
          {status === 'success' && visible.length > 0 && (
            <table className="dtable market-table">
              <thead>
                <tr>
                  <th><button type="button" className="sort" onClick={() => toggleSort('ticker')}>{t('common.ticker')}{sortIndicator('ticker')}</button></th>
                  <th><button type="button" className="sort" onClick={() => toggleSort('name')}>{t('common.company')}{sortIndicator('name')}</button></th>
                  <th className="num"><button type="button" className="sort" onClick={() => toggleSort('last_price')}>{t('market.headLast')}{sortIndicator('last_price')}</button></th>
                  <th className="num"><button type="button" className="sort" onClick={() => toggleSort('change_pct')}>{t('market.headChange')}{sortIndicator('change_pct')}</button></th>
                  <th className="num"><button type="button" className="sort" onClick={() => toggleSort('volume')}>{t('common.volume')}{sortIndicator('volume')}</button></th>
                  <th className="num">{t('market.headMax')}</th>
                  <th className="num">{t('market.headMin')}</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((tk) => (
                  <tr key={tk.ticker}>
                    <td className="ticker"><Link to={`/market/tickers/${tk.ticker}`}>{tk.ticker}</Link></td>
                    <td>{tk.name}</td>
                    <td className="num">{fmtPrice(tk.last_price)}</td>
                    <td className={`num ${tk.change_pct >= 0 ? 'gain' : 'loss'}`}>{fmtPercent(tk.change_pct)}</td>
                    <td className="num">{fmtNumber(tk.volume, 0)}</td>
                    <td className="num">{fmtPrice(tk.high)}</td>
                    <td className="num">{fmtPrice(tk.low)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* ── Indices tab ── */}
      {tab === 'indices' && (
        <div className="section-block">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('market.indicesKicker')}</span>
              <h2>{t('market.indicesTitlePre')} <em>{t('market.indicesTitleEm')}</em></h2>
            </div>
          </div>
          {indices.length === 0 ? (
            <div className="empty"><p>{t('market.loadingIndices')}</p></div>
          ) : (
            <table className="dtable">
              <thead>
                <tr>
                  <th>{t('market.headSymbol')}</th>
                  <th>{t('market.headName')}</th>
                  <th className="num">{t('market.headValue')}</th>
                  <th className="num">{t('market.headDayChange')}</th>
                  <th className="num">{t('market.headYtd')}</th>
                </tr>
              </thead>
              <tbody>
                {indices.map((idx) => (
                  <tr key={idx.symbol}>
                    <td className="ticker">{idx.symbol}</td>
                    <td>{idx.name}</td>
                    <td className="num">{fmtNumber(idx.value, 2)}</td>
                    <td className={`num ${idx.change_pct >= 0 ? 'gain' : 'loss'}`}>{fmtPercent(idx.change_pct)}</td>
                    <td className={`num ${idx.ytd_pct >= 0 ? 'gain' : 'loss'}`}>{fmtPercent(idx.ytd_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* ── Top Movers tab ── */}
      {tab === 'movers' && (
        <div className="section-block">
          <div className="section-bar">
            <div>
              <span className="kicker">{t('market.moversKicker')}</span>
              <h2>{t('market.moversTitlePre')} <em>{t('market.moversTitleEm')}</em></h2>
            </div>
            <div className="market-movers-toggle">
              <button
                type="button"
                className={`market-tab${moversDir === 'up' ? ' market-tab--active' : ''}`}
                onClick={() => setMoversDir('up')}
              >
                {t('market.gainers')}
              </button>
              <button
                type="button"
                className={`market-tab${moversDir === 'down' ? ' market-tab--active' : ''}`}
                onClick={() => setMoversDir('down')}
              >
                {t('market.decliners')}
              </button>
            </div>
          </div>
          {movers.length === 0 ? (
            <div className="empty"><p>{t('market.loading')}</p></div>
          ) : (
            <table className="dtable">
              <thead>
                <tr>
                  <th>{t('common.ticker')}</th>
                  <th>{t('common.company')}</th>
                  <th className="num">{t('market.headPriceRon')}</th>
                  <th className="num">{t('market.headVar')}</th>
                  <th className="num">{t('common.volume')}</th>
                </tr>
              </thead>
              <tbody>
                {movers.map((m) => (
                  <tr key={m.ticker}>
                    <td className="ticker"><Link to={`/market/tickers/${m.ticker}`}>{m.ticker}</Link></td>
                    <td>{m.name}</td>
                    <td className="num">{fmtPrice(m.last_price)}</td>
                    <td className={`num ${m.change_pct >= 0 ? 'gain' : 'loss'}`}>{fmtPercent(m.change_pct)}</td>
                    <td className="num">{fmtNumber(m.volume, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </>
  )
}

export default Market
