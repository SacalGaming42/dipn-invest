import { NavLink } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '../store/auth'
import { usePlans } from '../hooks/usePlans'
import { fmtMoney } from '../utils/format'

type Item = { to: string; labelKey: string; icon: React.ReactNode }

const investorItems: Item[] = [
  {
    to: '/dashboard',
    labelKey: 'nav.dashboard',
    icon: (
      <svg viewBox="0 0 24 24">
        <rect x="3" y="3" width="7" height="9" />
        <rect x="14" y="3" width="7" height="5" />
        <rect x="14" y="12" width="7" height="9" />
        <rect x="3" y="16" width="7" height="5" />
      </svg>
    ),
  },
  {
    to: '/portfolio',
    labelKey: 'nav.portfolio',
    icon: (
      <svg viewBox="0 0 24 24">
        <rect x="3" y="7" width="18" height="13" rx="1" />
        <path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
        <line x1="3" y1="13" x2="21" y2="13" />
      </svg>
    ),
  },
  {
    to: '/market',
    labelKey: 'nav.market',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M3 3v18h18" />
        <polyline points="7 14 11 10 15 13 21 6" />
      </svg>
    ),
  },
  {
    to: '/discovery',
    labelKey: 'nav.discovery',
    icon: (
      <svg viewBox="0 0 24 24">
        <circle cx="11" cy="11" r="8" />
        <path d="m21 21-4.35-4.35" />
        <path d="M11 8v6" />
        <path d="M8 11h6" />
      </svg>
    ),
  },
  {
    to: '/watchlist',
    labelKey: 'nav.watchlist',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M12 2 14.5 9 22 9.5 16 14 18 22 12 18 6 22 8 14 2 9.5 9.5 9z" />
      </svg>
    ),
  },
  {
    to: '/alerts',
    labelKey: 'nav.alerts',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
        <path d="M13.73 21a2 2 0 0 1-3.46 0" />
      </svg>
    ),
  },
  {
    to: '/orders/new',
    labelKey: 'nav.newOrder',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M12 5v14" />
        <path d="M5 12h14" />
      </svg>
    ),
  },
  {
    to: '/reports',
    labelKey: 'nav.reports',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
        <line x1="16" y1="13" x2="8" y2="13" />
        <line x1="16" y1="17" x2="8" y2="17" />
      </svg>
    ),
  },
  {
    to: '/news',
    labelKey: 'nav.news',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2" />
        <path d="M18 14h-8" />
        <path d="M15 18h-5" />
        <path d="M10 6h8v4h-8V6Z" />
      </svg>
    ),
  },
  {
    to: '/education',
    labelKey: 'nav.education',
    icon: (
      <svg viewBox="0 0 24 24">
        <path d="M4 19V6a2 2 0 0 1 2-2h14v15" />
        <path d="M6 17h14" />
        <path d="M6 21h14a2 2 0 0 0 2-2v0" />
      </svg>
    ),
  },
  {
    to: '/settings',
    labelKey: 'nav.settings',
    icon: (
      <svg viewBox="0 0 24 24">
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h0a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h0a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v0a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
      </svg>
    ),
  },
]

interface SidebarProps {
  isOpen: boolean
  onClose: () => void
}

function Sidebar({ isOpen, onClose }: SidebarProps) {
  const user = useAuthStore((s) => s.user)
  const isPremium = user?.subscription_tier === 'premium'
  const { premiumMonthly } = usePlans()
  const { t } = useTranslation()

  return (
    <aside className={`sidebar${isOpen ? ' is-open' : ''}`} aria-label={t('nav.sidebarLabel')}>
      <ul>
        {investorItems.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              onClick={onClose}
              className={({ isActive }) => (isActive ? 'active' : undefined)}
            >
              {item.icon}
              {t(item.labelKey)}
            </NavLink>
          </li>
        ))}
      </ul>

      {(user?.role === 'admin' || user?.role === 'qa') && (
        <ul className="sidebar__admin-nav">
          <li>
            <NavLink
              to="/admin/users"
              onClick={onClose}
              className={({ isActive }) => (isActive ? 'active' : undefined)}
            >
              <svg viewBox="0 0 24 24">
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                <circle cx="9" cy="7" r="4" />
                <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
                <path d="M16 3.13a4 4 0 0 1 0 7.75" />
              </svg>
              {t('nav.adminUsers')}
            </NavLink>
          </li>
        </ul>
      )}

      {!isPremium && (
        <div className="tier-card">
          <div className="tag">{t('nav.premiumTag')}</div>
          <h4>{t('nav.premiumTitle')}</h4>
          <p>{t('nav.premiumPitch')}</p>
          <NavLink to="/settings?tab=subscription" onClick={onClose}>
            {t('nav.upgrade')} · {fmtMoney(premiumMonthly)}
          </NavLink>
        </div>
      )}
    </aside>
  )
}

export default Sidebar
