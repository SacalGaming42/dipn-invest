import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import DataFreshnessPill from './DataFreshnessPill'
import LiveClock from './LiveClock'
import NotificationsDropdown from './NotificationsDropdown'
import SearchDrawer from './SearchDrawer'
import SessionStatusPill from './SessionStatusPill'
import TickerTape from './TickerTape'
import TradingModeToggle from './TradingModeToggle'
import UserMenu from './UserMenu'
import { useIsPaper } from '../store/tradingMode'

// The horizontal subnav (Acasă / Piață / Portofoliu / Setări) was removed
// once the sidebar was always present — it duplicated navigation that
// already lived in the left rail. The status row (trading mode, session
// pill, clock, feed-delay note) was kept because Luke uses it for at-a-
// glance market state.

// Hysteresis avoids a scroll-jitter feedback loop when the masthead's height
// changes pull the page upward enough to drop us back below a single
// threshold (which then expands the bar, which pushes content back down,
// which crosses the threshold again).
const SHRINK_AT_SCROLL_Y = 80
const EXPAND_AT_SCROLL_Y = 12

interface MastheadProps {
  onOpenSidebar: () => void
}

function Masthead({ onOpenSidebar }: MastheadProps) {
  const [shrunk, setShrunk] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const isPaper = useIsPaper()
  const { t } = useTranslation()

  useEffect(() => {
    function onScroll() {
      const y = window.scrollY
      setShrunk((cur) => {
        if (cur && y < EXPAND_AT_SCROLL_Y) return false
        if (!cur && y > SHRINK_AT_SCROLL_Y) return true
        return cur
      })
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  // Global '/' shortcut opens search, unless we're already typing in an input.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key !== '/' || e.metaKey || e.ctrlKey || e.altKey) return
      const t = e.target as HTMLElement | null
      const tag = t?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || t?.isContentEditable) return
      e.preventDefault()
      setSearchOpen(true)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <header className={`masthead${shrunk ? ' masthead--shrunk' : ''}${isPaper ? ' masthead--demo' : ''}`}>
      <div className="masthead-top">
        <NavLink to="/dashboard" className="brand" aria-label={t('masthead.brandHome')}>
          DIPN<span className="amp">&amp;</span>Invest
        </NavLink>

        <TickerTape />

        <div className="masthead-tools">
          <button
            type="button"
            className="app-menu-toggle"
            aria-label={t('masthead.openMenu')}
            onClick={onOpenSidebar}
          >
            <svg viewBox="0 0 24 24">
              <line x1="3" y1="6" x2="21" y2="6" />
              <line x1="3" y1="12" x2="21" y2="12" />
              <line x1="3" y1="18" x2="21" y2="18" />
            </svg>
          </button>
          <button
            type="button"
            className="tool-btn"
            aria-label={t('masthead.searchTicker')}
            title={t('masthead.searchHint')}
            onClick={() => setSearchOpen(true)}
          >
            <svg viewBox="0 0 24 24">
              <circle cx="11" cy="11" r="7" />
              <line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
          </button>
          <NotificationsDropdown />
          <UserMenu />
        </div>
      </div>

      <div className="subnav" role="complementary" aria-label={t('masthead.marketStatus')}>
        <div className="right">
          <TradingModeToggle />
          <SessionStatusPill />
          <span>
            <LiveClock />
          </span>
          <DataFreshnessPill />
        </div>
      </div>
      <SearchDrawer open={searchOpen} onClose={() => setSearchOpen(false)} />
    </header>
  )
}

export default Masthead
