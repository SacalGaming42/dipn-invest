import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { alertsApi } from '../services/alerts'
import { extractApiError } from '../services/errors'
import { useFocusTrap } from '../hooks/useFocusTrap'
import { fmtPrice } from '../utils/format'
import type { Alert, AlertDirection } from '../types/alerts'

interface AlertQuickModalProps {
  open: boolean
  ticker: string
  currentPrice: number | null
  existingAlert: Alert | null
  onClose: () => void
  onSaved: () => void
}

/**
 * Lightweight modal for creating or editing a single price alert.
 * When `existingAlert` is null → create mode (POST /alerts).
 * When `existingAlert` is set  → edit mode (PATCH /alerts/{id}, with delete option).
 */
function AlertQuickModal({
  open,
  ticker,
  currentPrice,
  existingAlert,
  onClose,
  onSaved,
}: AlertQuickModalProps) {
  const { t } = useTranslation()
  const isEdit = existingAlert !== null
  const [threshold, setThreshold] = useState('')
  const [direction, setDirection] = useState<AlertDirection>('above')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const modalRef = useRef<HTMLDivElement>(null)

  // Trap Tab focus inside the dialog; Escape closes it and focus returns to
  // the element that opened the modal.
  useFocusTrap(modalRef, open, onClose)

  // Reset form whenever the target alert / ticker changes (modal re-opens with
  // different context — switching from one ticker's bell to another).
  useEffect(() => {
    if (!open) return
    if (existingAlert) {
      setThreshold(existingAlert.threshold.toString())
      setDirection(existingAlert.direction)
    } else {
      setThreshold(currentPrice != null ? currentPrice.toFixed(2) : '')
      setDirection('above')
    }
    setError(null)
    // Focus the input on next tick so the dialog is fully painted.
    setTimeout(() => inputRef.current?.focus(), 0)
  }, [open, existingAlert, currentPrice, ticker])

  if (!open) return null

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    const thresholdNum = parseFloat(threshold)
    if (!Number.isFinite(thresholdNum) || thresholdNum <= 0) {
      setError(t('alertModal.invalidThreshold'))
      return
    }
    setBusy(true)
    setError(null)
    const promise = isEdit
      ? alertsApi.update(existingAlert!.id, {
          threshold: thresholdNum,
          direction,
          is_active: true,
        })
      : alertsApi.create({
          ticker,
          alert_type: 'price',
          threshold: thresholdNum,
          direction,
        })
    promise
      .then(() => {
        onSaved()
        onClose()
      })
      .catch((err: unknown) => {
        setError(extractApiError(err))
      })
      .finally(() => setBusy(false))
  }

  function handleDelete() {
    if (!existingAlert) return
    if (!confirm(t('alertModal.confirmDelete', { ticker, price: fmtPrice(existingAlert.threshold) })))
      return
    setBusy(true)
    setError(null)
    alertsApi
      .remove(existingAlert.id)
      .then(() => {
        onSaved()
        onClose()
      })
      .catch((err: unknown) => {
        setError(extractApiError(err))
      })
      .finally(() => setBusy(false))
  }

  return (
    <div className="alert-modal-backdrop" onClick={onClose} role="presentation">
      <div
        className="alert-modal"
        ref={modalRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="alert-modal-title"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="alert-modal__header">
          <div>
            <span className="kicker">{t('alertModal.kicker')}</span>
            <h2 id="alert-modal-title">
              {isEdit ? t('alertModal.edit') : t('alertModal.create')} · <em>{ticker}</em>
            </h2>
          </div>
          <button
            type="button"
            className="alert-modal__close"
            aria-label={t('alertModal.close')}
            onClick={onClose}
          >
            ×
          </button>
        </header>

        {currentPrice != null && (
          <p className="alert-modal__hint">
            {t('alertModal.currentPrice')} <strong>{fmtPrice(currentPrice)} RON</strong>
          </p>
        )}

        <form onSubmit={handleSubmit} className="alert-modal__form">
          <fieldset disabled={busy}>
            <legend className="sr-only">{t('alertModal.directionAria')}</legend>
            <div className="alert-modal__direction">
              <label className={direction === 'above' ? 'is-active' : undefined}>
                <input
                  type="radio"
                  name="direction"
                  value="above"
                  checked={direction === 'above'}
                  onChange={() => setDirection('above')}
                />
                <span>{t('alertModal.above')}</span>
              </label>
              <label className={direction === 'below' ? 'is-active' : undefined}>
                <input
                  type="radio"
                  name="direction"
                  value="below"
                  checked={direction === 'below'}
                  onChange={() => setDirection('below')}
                />
                <span>{t('alertModal.below')}</span>
              </label>
            </div>
          </fieldset>

          <label className="alert-modal__field">
            <span>{t('alertModal.threshold')}</span>
            <input
              ref={inputRef}
              type="number"
              step="0.01"
              min="0.01"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              disabled={busy}
              required
            />
          </label>

          {error && <p className="alert-modal__error">{error}</p>}

          <div className="alert-modal__actions">
            {isEdit && (
              <button
                type="button"
                className="auth-link"
                onClick={handleDelete}
                disabled={busy}
              >
                {t('alertModal.deleteAlert')}
              </button>
            )}
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={onClose}
              disabled={busy}
            >
              {t('common.cancel')}
            </button>
            <button type="submit" className="btn btn--persimmon btn--sm" disabled={busy}>
              {busy
                ? t('alertModal.saving')
                : isEdit
                  ? t('alertModal.save')
                  : t('alertModal.createBtn')}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default AlertQuickModal
