import { useTranslation } from 'react-i18next'
import HoldingsWidget from '../components/dashboard/HoldingsWidget'
import LiveChartWidget from '../components/dashboard/LiveChartWidget'
import PortfolioSummaryWidget from '../components/dashboard/PortfolioSummaryWidget'
import RecentOrdersWidget from '../components/dashboard/RecentOrdersWidget'
import WatchlistWidget from '../components/dashboard/WatchlistWidget'

function Dashboard() {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const today = new Date().toLocaleDateString(locale, {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })

  return (
    <>
      <div className="crumb">
        <span className="left">{t('dashboard.crumbLeft')}</span>
        <span>{t('dashboard.crumbRight', { date: today })}</span>
      </div>

      <PortfolioSummaryWidget />

      <LiveChartWidget />

      <HoldingsWidget />

      <div className="dashboard-grid">
        <WatchlistWidget />
        <RecentOrdersWidget />
      </div>
    </>
  )
}

export default Dashboard
