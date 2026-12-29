import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useFetch } from '../hooks/useFetch'
import { usePlans } from '../hooks/usePlans'
import { marketApi } from '../services/market'
import { ordersApi } from '../services/orders'
import { extractApiError } from '../services/errors'
import { useAuthStore } from '../store/auth'
import { useIsPaper } from '../store/tradingMode'
import { fmtMoney, fmtPrice } from '../utils/format'
import type { OrderType, OrderValidity, PlaceOrderRequest } from '../types/orders'
import type { Quote } from '../types/market'

type PriceMode = 'market' | 'limit'

function NewOrder() {
  const { t } = useTranslation()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const initialTicker = (searchParams.get('ticker') ?? '').toUpperCase()
  const initialSide = (searchParams.get('side') === 'sell' ? 'sell' : 'buy') as OrderType

  const tickersFetch = useFetch(() => marketApi.listTickers(), [])
  const tickers: Quote[] = tickersFetch.data?.items ?? []

  const [ticker, setTicker] = useState<string>(initialTicker)
  const [side, setSide] = useState<OrderType>(initialSide)
  const [quantity, setQuantity] = useState<string>('1')
  const [priceMode, setPriceMode] = useState<PriceMode>('market')
  const [limitPrice, setLimitPrice] = useState<string>('')
  const [validity, setValidity] = useState<OrderValidity>('day')
  const isPaper = useIsPaper()

  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<{ id: number } | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [downloadingPdf, setDownloadingPdf] = useState(false)

  async function downloadConfirmation(orderId: number) {
    setDownloadingPdf(true)
    setError(null)
    try {
      await ordersApi.downloadConfirmationPdf(orderId)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setDownloadingPdf(false)
    }
  }

  useEffect(() => {
    if (!ticker && tickers.length > 0) {
      setTicker(tickers[0].ticker)
    }
  }, [ticker, tickers])

  const selectedQuote = useMemo(
    () => tickers.find((tt) => tt.ticker === ticker) ?? null,
    [ticker, tickers],
  )

  const referencePrice = useMemo(() => {
    if (priceMode === 'limit') {
      const n = Number.parseFloat(limitPrice.replace(',', '.'))
      return Number.isFinite(n) && n > 0 ? n : null
    }
    return selectedQuote?.last_price ?? null
  }, [priceMode, limitPrice, selectedQuote])

  const qtyNum = Number.parseInt(quantity, 10)
  const estimatedCost =
    Number.isFinite(qtyNum) && qtyNum > 0 && referencePrice !== null
      ? qtyNum * referencePrice
      : null

  const user = useAuthStore((s) => s.user)
  const plans = usePlans()
  const isPremium = user?.subscription_tier === 'premium'
  const commissionPct = isPremium ? plans.premiumCommissionPct : plans.freeCommissionPct
  const commissionMin = isPremium ? plans.premiumCommissionMin : plans.freeCommissionMin
  const commission =
    estimatedCost !== null && estimatedCost > 0
      ? Math.max(commissionPct * estimatedCost, commissionMin)
      : null
  const total =
    estimatedCost !== null && commission !== null
      ? side === 'buy'
        ? estimatedCost + commission
        : estimatedCost - commission
      : null

  const canSubmit =
    !submitting &&
    ticker.length > 0 &&
    Number.isFinite(qtyNum) &&
    qtyNum > 0 &&
    (priceMode === 'market' || (referencePrice !== null && referencePrice > 0))

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    setError(null)
    setSubmitting(true)
    try {
      const body: PlaceOrderRequest = {
        ticker,
        order_type: side,
        quantity: qtyNum,
        price: priceMode === 'limit' ? referencePrice : null,
        validity,
        is_paper: isPaper,
      }
      const placed = await ordersApi.place(body)
      setSuccess({ id: placed.id })
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  function reset() {
    setSuccess(null)
    setError(null)
    setQuantity('1')
    setPriceMode('market')
    setLimitPrice('')
  }

  return (
    <>
      <div className="crumb">
        <span className="left">{t('newOrder.crumbLeft')}</span>
        <span>{t('newOrder.crumbRight')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('newOrder.kicker')}</div>
          <h1>
            {t('newOrder.titlePre')} <em>{t('newOrder.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('newOrder.lede')}
          </p>
        </div>
        <div className="meta">
          {isPaper ? t('newOrder.metaPaper') : t('newOrder.metaReal')}
          <strong>{side === 'buy' ? t('newOrder.metaBuy') : t('newOrder.metaSell')}</strong>
        </div>
      </div>

      {success ? (
        <div className="section-block order-success">
          <div className="success-card">
            <div className="kicker">{t('newOrder.confirmKicker')}</div>
            <h2>
              {t('newOrder.orderPlacedPre')} <em>#{success.id}</em> {t('newOrder.orderPlacedSuffix')}
            </h2>
            <p>
              {isPaper ? t('newOrder.executedPaper') : t('newOrder.executedReal')}
            </p>
            <div className="success-actions">
              <button type="button" className="btn btn--primary" onClick={reset}>
                {t('newOrder.placeAnother')}
              </button>
              <Link to="/portfolio" className="btn btn--ghost">
                {t('newOrder.viewPortfolio')}
              </Link>
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => downloadConfirmation(success.id)}
                disabled={downloadingPdf}
              >
                {downloadingPdf ? t('newOrder.generatingPdf') : t('newOrder.pdfConfirmation')}
              </button>
            </div>
            {error && <div className="auth-error">{error}</div>}
          </div>
        </div>
      ) : (
        <div className="section-block">
          <form onSubmit={onSubmit} className="order-form" noValidate>
            <div className="order-grid">
              <div className="field">
                <label htmlFor="ord-ticker">{t('newOrder.ticker')}</label>
                <select
                  id="ord-ticker"
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value)}
                  disabled={tickersFetch.status !== 'success'}
                >
                  {tickersFetch.status === 'loading' && <option>{t('newOrder.loadingTickers')}</option>}
                  {tickersFetch.status === 'error' && <option>{t('newOrder.feedUnavailable')}</option>}
                  {tickers.map((tk) => (
                    <option key={tk.ticker} value={tk.ticker}>
                      {tk.ticker} — {tk.name}
                    </option>
                  ))}
                </select>
                {selectedQuote && (
                  <div className="field-hint">
                    {t('newOrder.lastPrice')} <strong>{fmtPrice(selectedQuote.last_price)}</strong> RON
                  </div>
                )}
              </div>

              <div className="field">
                <label>{t('newOrder.orderType')}</label>
                <div className="side-switch" role="radiogroup" aria-label={t('newOrder.orderType')}>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={side === 'buy'}
                    className={`buy${side === 'buy' ? ' active' : ''}`}
                    onClick={() => setSide('buy')}
                  >
                    {t('newOrder.buy')}
                  </button>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={side === 'sell'}
                    className={`sell${side === 'sell' ? ' active' : ''}`}
                    onClick={() => setSide('sell')}
                  >
                    {t('newOrder.sell')}
                  </button>
                </div>
              </div>

              <div className="field">
                <label htmlFor="ord-qty">{t('newOrder.quantity')}</label>
                <input
                  id="ord-qty"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  step={1}
                  value={quantity}
                  onChange={(e) => setQuantity(e.target.value)}
                />
              </div>

              <div className="field">
                <label>{t('newOrder.price')}</label>
                <div className="seg-switch" role="radiogroup" aria-label={t('newOrder.priceAria')}>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={priceMode === 'market'}
                    className={priceMode === 'market' ? 'active' : ''}
                    onClick={() => setPriceMode('market')}
                  >
                    {t('newOrder.market')}
                  </button>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={priceMode === 'limit'}
                    className={priceMode === 'limit' ? 'active' : ''}
                    onClick={() => setPriceMode('limit')}
                  >
                    {t('newOrder.limit')}
                  </button>
                </div>
                {priceMode === 'limit' && (
                  <input
                    type="text"
                    inputMode="decimal"
                    placeholder="ex. 32,50"
                    value={limitPrice}
                    onChange={(e) => setLimitPrice(e.target.value)}
                    style={{ marginTop: 8 }}
                  />
                )}
              </div>

              <div className="field">
                <label>{t('newOrder.validity')}</label>
                <div className="seg-switch" role="radiogroup" aria-label={t('newOrder.validityAria')}>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={validity === 'day'}
                    className={validity === 'day' ? 'active' : ''}
                    onClick={() => setValidity('day')}
                  >
                    {t('newOrder.validityDay')}
                  </button>
                  <button
                    type="button"
                    role="radio"
                    aria-checked={validity === 'gtc'}
                    className={validity === 'gtc' ? 'active' : ''}
                    onClick={() => setValidity('gtc')}
                  >
                    {t('newOrder.validityGtc')}
                  </button>
                </div>
              </div>

              <div className="field">
                <label>{t('newOrder.account')}</label>
                <div className="order-account-readout">
                  <strong>{isPaper ? t('newOrder.accountPaper') : t('newOrder.accountReal')}</strong>
                  <span>
                    {t('newOrder.accountHint')}
                  </span>
                </div>
              </div>
            </div>

            <div className="order-summary">
              <div className="summary-line">
                <span className="kicker">{t('newOrder.orderValue')}</span>
                <strong>{estimatedCost !== null ? fmtMoney(estimatedCost) : '—'}</strong>
              </div>
              <div className="summary-line summary-line--commission">
                <span className="kicker">
                  {t('newOrder.commission')}
                  <small>
                    {isPremium
                      ? t('newOrder.commissionFreePremium')
                      : t('newOrder.commissionDetail', {
                          pct: (commissionPct * 100).toFixed(2).replace('.', ','),
                          min: fmtMoney(commissionMin),
                        })}
                  </small>
                </span>
                <strong>{isPremium ? fmtMoney(0) : commission !== null ? fmtMoney(commission) : '—'}</strong>
              </div>
              <div className="summary-line summary-line--total">
                <span className="kicker">{side === 'buy' ? t('newOrder.totalToPay') : t('newOrder.totalReceived')}</span>
                <strong className={side === 'buy' ? 'loss' : 'gain'}>
                  {total !== null ? fmtMoney(total) : '—'}
                </strong>
              </div>
              <p className="summary-hint">
                {priceMode === 'market' ? t('newOrder.summaryMarket') : t('newOrder.summaryLimit')}
              </p>
              {!isPremium && (
                <Link to="/settings?tab=subscription" className="summary-upgrade">
                  {t('newOrder.premiumUpsell')}
                </Link>
              )}
            </div>

            {error && <div className="auth-error">{error}</div>}

            <div className="order-actions">
              <button
                type="submit"
                disabled={!canSubmit}
                className={`btn btn--primary btn--lg order-submit ${
                  side === 'buy' ? 'is-buy' : 'is-sell'
                }`}
              >
                {submitting
                  ? t('newOrder.submitting')
                  : side === 'buy'
                    ? t('newOrder.buyAction', { ticker: ticker || '' }).trim()
                    : t('newOrder.sellAction', { ticker: ticker || '' }).trim()}
              </button>
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => navigate(-1)}
              >
                {t('common.cancel')}
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  )
}

export default NewOrder
