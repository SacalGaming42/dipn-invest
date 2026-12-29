import { useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams, Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import { usePlans } from '../hooks/usePlans'
import { subscriptionsApi } from '../services/subscriptions'
import { extractApiError } from '../services/errors'
import { fmtMoney } from '../utils/format'
import type { BillingCycle } from '../types/subscription'

function Checkout() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { premiumMonthly, premiumYearly } = usePlans()

  const cycle: BillingCycle = params.get('plan') === 'yearly' ? 'yearly' : 'monthly'
  const amount = cycle === 'yearly' ? premiumYearly : premiumMonthly
  const cycleLabel = cycle === 'yearly' ? t('checkout.yearly') : t('checkout.monthly')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)

    try {
      const { url } = await subscriptionsApi.checkout({ billing_cycle: cycle })
      if (url.startsWith('/') || url.startsWith(window.location.origin)) {
        navigate(url.replace(window.location.origin, ''), { replace: true })
      } else {
        window.location.href = url
      }
    } catch (err) {
      setError(extractApiError(err))
      setLoading(false)
    }
  }

  return (
    <div className="checkout-page">
      <div className="checkout-card">
        <header className="checkout-card__header">
          <Link to="/settings" className="checkout-card__close" aria-label={t('checkout.backAria')}>
            ←
          </Link>
          <div className="checkout-card__brand">
            <strong>DIPN</strong> Invest
          </div>
          <span className="checkout-card__lock" aria-hidden="true">🔒</span>
        </header>

        <div className="checkout-card__plan">
          <div className="checkout-card__plan-line">
            <span>{t('checkout.planPrefix')} {cycleLabel}</span>
            <strong>{fmtMoney(amount)}</strong>
          </div>
          <p className="checkout-card__plan-hint">
            {t('checkout.renewalNote')}
          </p>
        </div>

        <form className="checkout-form" onSubmit={onSubmit} noValidate>
          <p className="checkout-stripe-notice">
            {t('checkout.stripeNote')}
          </p>

          {error && <div className="checkout-form__err">{error}</div>}

          <button
            type="submit"
            className="checkout-pay-btn"
            disabled={loading}
          >
            {loading ? t('checkout.redirecting') : t('checkout.continueWith', { amount: fmtMoney(amount), cycle: cycleLabel })}
          </button>

          <p className="checkout-disclaimer">
            <Trans i18nKey="checkout.disclaimer">
              <strong>Stripe</strong>
            </Trans>
          </p>
        </form>

        <footer className="checkout-card__footer">
          <span>{t('checkout.securedBy')}</span>
        </footer>
      </div>
    </div>
  )
}

export default Checkout
