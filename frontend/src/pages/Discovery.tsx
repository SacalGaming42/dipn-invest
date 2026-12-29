import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../hooks/useFetch'
import { marketApi } from '../services/market'
import type { ScreenerFilters, ScreenerItem } from '../services/market'
import { fmtMarketCap, fmtNumber, fmtPercent, fmtPrice } from '../utils/format'

type Tab = 'index' | 'sector' | 'screener'

const INDICES = ['BET', 'BET-Plus', 'BET-BK', 'BET-TR', 'BET-NG', 'BET-FI']

const SORT_OPTIONS: { value: ScreenerFilters['sort_by']; labelKey: string }[] = [
  { value: 'market_cap', labelKey: 'discovery.sortMarketCap' },
  { value: 'pe_ratio', labelKey: 'discovery.sortPe' },
  { value: 'dividend_yield_pct', labelKey: 'discovery.sortDividend' },
  { value: 'avg_volume_3m', labelKey: 'discovery.sortVolume' },
  { value: 'name', labelKey: 'discovery.sortName' },
]

function TickerRow({ ticker, name, last_price, change_pct, volume }: {
  ticker: string; name: string; last_price: number; change_pct: number; volume: number
}) {
  const pos = change_pct >= 0
  return (
    <tr>
      <td><Link to={`/market/tickers/${ticker}`} className="ticker-link">{ticker}</Link></td>
      <td className="name-cell">{name}</td>
      <td className="num">{fmtPrice(last_price)}</td>
      <td className={`num ${pos ? 'up' : 'down'}`}>{fmtPercent(change_pct)}</td>
      <td className="num">{fmtNumber(volume, 0)}</td>
    </tr>
  )
}

function ScreenerRow({ item }: { item: ScreenerItem }) {
  return (
    <tr>
      <td><Link to={`/market/tickers/${item.ticker}`} className="ticker-link">{item.ticker}</Link></td>
      <td className="name-cell">{item.name}</td>
      <td>{item.sector ?? '—'}</td>
      <td className="num">{fmtMarketCap(item.market_cap)}</td>
      <td className="num">{item.pe_ratio != null ? fmtNumber(item.pe_ratio) : '—'}</td>
      <td className="num">{item.dividend_yield_pct != null ? `${fmtNumber(item.dividend_yield_pct, 2)}%` : '—'}</td>
      <td className="num">{item.avg_volume_3m != null ? fmtNumber(item.avg_volume_3m, 0) : '—'}</td>
    </tr>
  )
}

function QuoteTableHead() {
  const { t } = useTranslation()
  return (
    <thead>
      <tr>
        <th>{t('discovery.colSymbol')}</th>
        <th>{t('discovery.colCompany')}</th>
        <th className="num">{t('discovery.colPrice')}</th>
        <th className="num">{t('discovery.colChange')}</th>
        <th className="num">{t('discovery.colVolume')}</th>
      </tr>
    </thead>
  )
}

function IndexTab() {
  const { t } = useTranslation()
  const [selectedIndex, setSelectedIndex] = useState('BET')
  const { data, status } = useFetch(
    () => marketApi.discoverByIndex(selectedIndex),
    [selectedIndex],
  )

  return (
    <div className="discovery-panel">
      <div className="discovery-index-tabs">
        {INDICES.map((idx) => (
          <button
            key={idx}
            className={`index-chip${selectedIndex === idx ? ' active' : ''}`}
            onClick={() => setSelectedIndex(idx)}
          >
            {idx}
          </button>
        ))}
      </div>

      {status === 'loading' && <p className="loading-msg">{t('discovery.loading')}</p>}
      {status === 'error' && <p className="error-msg">{t('discovery.loadError')}</p>}
      {data && (
        <>
          <p className="discovery-meta">
            {t('discovery.indexMeta', { count: data.constituents ?? data.items.length, index: data.index })}
          </p>
          <div className="table-scroll">
            <table className="market-table">
              <QuoteTableHead />
              <tbody>
                {data.items.map((q) => (
                  <TickerRow key={q.ticker} {...q} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

function SectorTab() {
  const { t } = useTranslation()
  const [selectedSector, setSelectedSector] = useState<string | null>(null)
  const { data: sectorsData } = useFetch(() => marketApi.listSectors(), [])
  const { data: sectorData, status } = useFetch(
    () => (selectedSector ? marketApi.discoverBySector(selectedSector) : Promise.resolve(null)),
    [selectedSector],
  )

  const sectors = sectorsData?.sectors ?? []

  return (
    <div className="discovery-panel discovery-sector">
      <aside className="sector-list">
        <h3>{t('discovery.sectors')}</h3>
        {sectors.length === 0 && <p className="loading-msg">{t('discovery.loading')}</p>}
        <ul>
          {sectors.map((s) => (
            <li key={s}>
              <button
                className={`sector-item${selectedSector === s ? ' active' : ''}`}
                onClick={() => setSelectedSector(s)}
              >
                {s}
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <div className="sector-content">
        {!selectedSector && (
          <p className="discovery-empty">{t('discovery.selectSector')}</p>
        )}
        {selectedSector && status === 'loading' && <p className="loading-msg">{t('discovery.loading')}</p>}
        {selectedSector && sectorData && sectorData.items && (
          <>
            <p className="discovery-meta">
              {t('discovery.sectorMeta', { count: sectorData.count })} <strong>{selectedSector}</strong>
            </p>
            <div className="table-scroll">
              <table className="market-table">
                <QuoteTableHead />
                <tbody>
                  {sectorData.items.map((q) => (
                    <TickerRow key={q.ticker} {...q} />
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function ScreenerTab() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState<ScreenerFilters>({
    sort_by: 'market_cap',
    sort_dir: 'desc',
    limit: 50,
    offset: 0,
  })
  const [applied, setApplied] = useState<ScreenerFilters>(filters)
  const { data, status } = useFetch(() => marketApi.screen(applied), [applied])

  function num(val: string) {
    const n = parseFloat(val)
    return isNaN(n) ? undefined : n
  }

  return (
    <div className="discovery-panel screener-panel">
      <div className="screener-filters">
        <div className="filter-group">
          <label>{t('discovery.mcapMin')}</label>
          <input
            type="number"
            placeholder={t('discovery.egPlaceholder', { value: '1000000' })}
            onChange={(e) => setFilters((f) => ({ ...f, market_cap_min: num(e.target.value) }))}
          />
        </div>
        <div className="filter-group">
          <label>{t('discovery.mcapMax')}</label>
          <input
            type="number"
            placeholder={t('discovery.egPlaceholder', { value: '10000000000' })}
            onChange={(e) => setFilters((f) => ({ ...f, market_cap_max: num(e.target.value) }))}
          />
        </div>
        <div className="filter-group">
          <label>{t('discovery.peMin')}</label>
          <input
            type="number"
            step="0.1"
            placeholder={t('discovery.egPlaceholder', { value: '5' })}
            onChange={(e) => setFilters((f) => ({ ...f, pe_min: num(e.target.value) }))}
          />
        </div>
        <div className="filter-group">
          <label>{t('discovery.peMax')}</label>
          <input
            type="number"
            step="0.1"
            placeholder={t('discovery.egPlaceholder', { value: '30' })}
            onChange={(e) => setFilters((f) => ({ ...f, pe_max: num(e.target.value) }))}
          />
        </div>
        <div className="filter-group">
          <label>{t('discovery.divMin')}</label>
          <input
            type="number"
            step="0.1"
            placeholder={t('discovery.egPlaceholder', { value: '2' })}
            onChange={(e) => setFilters((f) => ({ ...f, div_yield_min: num(e.target.value) }))}
          />
        </div>
        <div className="filter-group">
          <label>{t('discovery.volMin')}</label>
          <input
            type="number"
            placeholder={t('discovery.egPlaceholder', { value: '10000' })}
            onChange={(e) => setFilters((f) => ({ ...f, volume_min: num(e.target.value) }))}
          />
        </div>
        <div className="filter-group">
          <label>{t('discovery.sortBy')}</label>
          <select
            value={filters.sort_by}
            onChange={(e) =>
              setFilters((f) => ({ ...f, sort_by: e.target.value as ScreenerFilters['sort_by'] }))
            }
          >
            {SORT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{t(o.labelKey)}</option>
            ))}
          </select>
        </div>
        <div className="filter-group">
          <label>{t('discovery.sortDir')}</label>
          <select
            value={filters.sort_dir}
            onChange={(e) =>
              setFilters((f) => ({ ...f, sort_dir: e.target.value as 'asc' | 'desc' }))
            }
          >
            <option value="desc">{t('discovery.desc')}</option>
            <option value="asc">{t('discovery.asc')}</option>
          </select>
        </div>
        <button className="btn-apply" onClick={() => setApplied({ ...filters, offset: 0 })}>
          {t('discovery.applyFilters')}
        </button>
      </div>

      {status === 'loading' && <p className="loading-msg">{t('discovery.loading')}</p>}
      {status === 'error' && <p className="error-msg">{t('discovery.loadError')}</p>}
      {data && (
        <>
          <p className="discovery-meta">{t('discovery.results', { count: data.total })}</p>
          <div className="table-scroll">
            <table className="market-table screener-table">
              <thead>
                <tr>
                  <th>{t('discovery.colSymbol')}</th>
                  <th>{t('discovery.colCompany')}</th>
                  <th>{t('discovery.colSector')}</th>
                  <th className="num">{t('discovery.colMarketCap')}</th>
                  <th className="num">{t('discovery.colPe')}</th>
                  <th className="num">{t('discovery.colDividend')}</th>
                  <th className="num">{t('discovery.colVol3m')}</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <ScreenerRow key={item.ticker} item={item} />
                ))}
              </tbody>
            </table>
          </div>
          {data.total > (applied.limit ?? 50) && (
            <div className="screener-pagination">
              <button
                disabled={(applied.offset ?? 0) === 0}
                onClick={() =>
                  setApplied((f) => ({ ...f, offset: Math.max(0, (f.offset ?? 0) - (f.limit ?? 50)) }))
                }
              >
                {t('discovery.prev')}
              </button>
              <span>
                {t('discovery.pageRange', {
                  from: (applied.offset ?? 0) + 1,
                  to: Math.min((applied.offset ?? 0) + (applied.limit ?? 50), data.total),
                  total: data.total,
                })}
              </span>
              <button
                disabled={(applied.offset ?? 0) + (applied.limit ?? 50) >= data.total}
                onClick={() =>
                  setApplied((f) => ({ ...f, offset: (f.offset ?? 0) + (f.limit ?? 50) }))
                }
              >
                {t('discovery.next')}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

const TABS: { id: Tab; labelKey: string }[] = [
  { id: 'index', labelKey: 'discovery.tabIndex' },
  { id: 'sector', labelKey: 'discovery.tabSector' },
  { id: 'screener', labelKey: 'discovery.tabScreener' },
]

export default function Discovery() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<Tab>('index')

  return (
    <div className="discovery-page">
      <header className="page-header">
        <h1>{t('discovery.title')}</h1>
        <p className="subtitle">{t('discovery.subtitle')}</p>
      </header>

      <nav className="discovery-tabs">
        {TABS.map((tb) => (
          <button
            key={tb.id}
            className={`tab-btn${tab === tb.id ? ' active' : ''}`}
            onClick={() => setTab(tb.id)}
          >
            {t(tb.labelKey)}
          </button>
        ))}
      </nav>

      {tab === 'index' && <IndexTab />}
      {tab === 'sector' && <SectorTab />}
      {tab === 'screener' && <ScreenerTab />}
    </div>
  )
}
