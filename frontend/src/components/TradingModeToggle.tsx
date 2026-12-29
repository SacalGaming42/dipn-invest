import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuthStore } from '../store/auth'
import { useTradingMode } from '../store/tradingMode'

function TradingModeToggle() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const mode = useTradingMode((s) => s.mode)
  const setMode = useTradingMode((s) => s.setMode)
  const liveAllowed = user?.kyc_status === 'approved'

  useEffect(() => {
    if (mode === 'real' && !liveAllowed) {
      setMode('paper')
    }
  }, [mode, liveAllowed, setMode])

  return (
    <div className="trading-mode" role="tablist" aria-label={t('tradingMode.aria')}>
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'paper'}
        className={`trading-mode__btn${mode === 'paper' ? ' is-active' : ''}`}
        onClick={() => setMode('paper')}
      >
        {t('tradingMode.demo')}
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'real'}
        className={`trading-mode__btn${mode === 'real' ? ' is-active' : ''}`}
        onClick={() => liveAllowed && setMode('real')}
        disabled={!liveAllowed}
        title={liveAllowed ? '' : t('tradingMode.needKyc')}
      >
        {t('tradingMode.real')}
      </button>
    </div>
  )
}

export default TradingModeToggle
