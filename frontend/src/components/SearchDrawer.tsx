import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { marketApi } from '../services/market'
import { useFocusTrap } from '../hooks/useFocusTrap'
import type { Quote } from '../types/market'

interface SearchDrawerProps {
  open: boolean
  onClose: () => void
}

interface Result {
  kind: 'ticker' | 'page'
  ticker?: string
  name: string
  to: string
}

function SearchDrawer({ open, onClose }: SearchDrawerProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(0)
  const [tickers, setTickers] = useState<Quote[]>([])
  const inputRef = useRef<HTMLInputElement>(null)
  const drawerRef = useRef<HTMLDivElement>(null)

  // Tab/Shift+Tab stay inside the drawer; Escape closes it (the hook also
  // restores focus to the element that opened the drawer).
  useFocusTrap(drawerRef, open, onClose)

  const PAGES: Result[] = useMemo(() => [
    { kind: 'page', name: t('searchDrawer.pages.dashboard'), to: '/dashboard' },
    { kind: 'page', name: t('searchDrawer.pages.market'), to: '/market' },
    { kind: 'page', name: t('searchDrawer.pages.portfolio'), to: '/portfolio' },
    { kind: 'page', name: t('searchDrawer.pages.newOrder'), to: '/orders/new' },
    { kind: 'page', name: t('searchDrawer.pages.education'), to: '/education' },
    { kind: 'page', name: t('searchDrawer.pages.settings'), to: '/settings' },
    { kind: 'page', name: t('searchDrawer.pages.profile'), to: '/settings?tab=profile' },
    { kind: 'page', name: t('searchDrawer.pages.security'), to: '/settings?tab=security' },
    { kind: 'page', name: t('searchDrawer.pages.sessions'), to: '/settings?tab=sessions' },
    { kind: 'page', name: t('searchDrawer.pages.subscription'), to: '/settings?tab=subscription' },
    { kind: 'page', name: t('searchDrawer.pages.deleteAccount'), to: '/settings?tab=danger' },
  ], [t])

  useEffect(() => {
    if (open && tickers.length === 0) {
      marketApi.listTickers().then((data) => setTickers(data.items)).catch(() => {
        // silent
      })
    }
  }, [open, tickers.length])

  useEffect(() => {
    if (open) {
      setQuery('')
      setSelected(0)
      window.setTimeout(() => inputRef.current?.focus(), 50)
    }
  }, [open])

  const results: Result[] = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return PAGES.slice(0, 6)
    const tickerHits: Result[] = tickers
      .filter((tk) => tk.ticker.toLowerCase().includes(q) || tk.name.toLowerCase().includes(q))
      .slice(0, 8)
      .map((tk) => ({
        kind: 'ticker',
        ticker: tk.ticker,
        name: tk.name,
        to: `/market/tickers/${tk.ticker}`,
      }))
    const pageHits = PAGES.filter((p) => p.name.toLowerCase().includes(q)).slice(0, 4)
    return [...tickerHits, ...pageHits]
  }, [query, tickers, PAGES])

  function pick(r: Result) {
    onClose()
    navigate(r.to)
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelected((i) => Math.min(i + 1, results.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelected((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const hit = results[selected]
      if (hit) pick(hit)
    }
  }

  if (!open) return null

  return (
    <>
      <div className="search-backdrop" onClick={onClose} aria-hidden="true" />
      <div className="search-drawer" ref={drawerRef} role="dialog" aria-modal="true" aria-label={t('searchDrawer.aria')}>
        <div className="search-drawer__input">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <circle cx="11" cy="11" r="7" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setSelected(0)
            }}
            onKeyDown={onKeyDown}
            placeholder={t('searchDrawer.placeholder')}
            autoComplete="off"
            spellCheck={false}
          />
          <kbd>{t('searchDrawer.esc')}</kbd>
        </div>
        <div className="search-drawer__results">
          {results.length === 0 && (
            <div className="search-drawer__empty">
              {t('searchDrawer.empty', { query })}
            </div>
          )}
          {results.map((r, i) => (
            <button
              key={`${r.kind}-${r.to}`}
              type="button"
              className={`search-result${i === selected ? ' is-active' : ''}`}
              onClick={() => pick(r)}
              onMouseEnter={() => setSelected(i)}
            >
              <span className={`search-result__tag search-result__tag--${r.kind}`}>
                {r.kind === 'ticker' ? r.ticker : t('searchDrawer.page')}
              </span>
              <span className="search-result__name">{r.name}</span>
            </button>
          ))}
        </div>
      </div>
    </>
  )
}

export default SearchDrawer
