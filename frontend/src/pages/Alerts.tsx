import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import { useFetch } from '../hooks/useFetch'
import { alertsApi } from '../services/alerts'
import type { Alert, AlertCreateRequest, AlertDirection, AlertType } from '../services/alerts'
import { useAuthStore } from '../store/auth'
import { fmtNumber } from '../utils/format'

const TYPE_OPTS: { value: AlertType; labelKey: string; hintKey: string }[] = [
  { value: 'price', labelKey: 'alertsPage.typePrice', hintKey: 'alertsPage.typePriceHint' },
  { value: 'pct_move', labelKey: 'alertsPage.typePct', hintKey: 'alertsPage.typePctHint' },
  { value: 'volume_spike', labelKey: 'alertsPage.typeVolume', hintKey: 'alertsPage.typeVolumeHint' },
]

const PRICE_DIRS: { value: AlertDirection; labelKey: string }[] = [
  { value: 'above', labelKey: 'alertsPage.dirAbove' },
  { value: 'below', labelKey: 'alertsPage.dirBelow' },
]
const PCT_DIRS: { value: AlertDirection; labelKey: string }[] = [
  { value: 'up', labelKey: 'alertsPage.dirUp' },
  { value: 'down', labelKey: 'alertsPage.dirDown' },
  { value: 'either', labelKey: 'alertsPage.dirEither' },
]

function thresholdLabel(t: TFunction, type: AlertType): string {
  if (type === 'price') return t('alertsPage.thresholdPrice')
  if (type === 'pct_move') return t('alertsPage.thresholdPct')
  return t('alertsPage.thresholdVolume')
}

function thresholdHint(t: TFunction, type: AlertType): string {
  if (type === 'price') return t('alertsPage.thresholdPriceHint')
  if (type === 'pct_move') return t('alertsPage.thresholdPctHint')
  return t('alertsPage.thresholdVolumeHint')
}

function typeBadgeLabel(t: TFunction, type: AlertType): string {
  switch (type) {
    case 'price': return t('alertsPage.badgePrice')
    case 'pct_move': return t('alertsPage.badgePct')
    case 'volume_spike': return t('alertsPage.badgeVolume')
  }
}

function directionLabel(t: TFunction, dir: AlertDirection, type: AlertType): string {
  if (type === 'pct_move') {
    switch (dir) {
      case 'up': return t('alertsPage.condUp')
      case 'down': return t('alertsPage.condDown')
      case 'either': return t('alertsPage.condEither')
      default: return dir
    }
  }
  if (type === 'volume_spike') return t('alertsPage.condVolume')
  return dir === 'above' ? t('alertsPage.condAbove') : t('alertsPage.condBelow')
}

function AlertCard({ alert, onUpdate, onDelete }: {
  alert: Alert
  onUpdate: (id: number, patch: { threshold?: number; direction?: AlertDirection; is_active?: boolean }) => void
  onDelete: (id: number) => void
}) {
  const { t, i18n } = useTranslation()
  const dateLocale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const [editing, setEditing] = useState(false)
  const [threshold, setThreshold] = useState(String(alert.threshold))
  const [direction, setDirection] = useState<AlertDirection>(alert.direction)
  const [saving, setSaving] = useState(false)

  const dirs = alert.alert_type === 'pct_move' ? PCT_DIRS : alert.alert_type === 'price' ? PRICE_DIRS : []

  async function save() {
    setSaving(true)
    await onUpdate(alert.id, { threshold: parseFloat(threshold), direction })
    setSaving(false)
    setEditing(false)
  }

  const typeLabel = typeBadgeLabel(t, alert.alert_type)
  const dirLabel = directionLabel(t, alert.direction, alert.alert_type)
  const thUnit = alert.alert_type === 'pct_move' ? '%' : alert.alert_type === 'price' ? ' RON' : ''

  return (
    <div className={`alert-card${!alert.is_active ? ' alert-card--inactive' : ''}`}>
      <div className="alert-card__header">
        <Link to={`/market/tickers/${alert.ticker}`} className="ticker-link alert-ticker">{alert.ticker}</Link>
        <span className={`alert-type-badge alert-type--${alert.alert_type}`}>{typeLabel}</span>
        {alert.is_active ? (
          <span className="alert-status alert-status--active">{t('alertsPage.statusActive')}</span>
        ) : (
          <span className="alert-status alert-status--triggered">
            {t('alertsPage.statusTriggered')} {alert.triggered_at ? new Date(alert.triggered_at).toLocaleDateString(dateLocale) : ''}
          </span>
        )}
      </div>

      {editing ? (
        <div className="alert-edit-form">
          <div className="alert-edit-row">
            <label>{t('alertsPage.threshold')}</label>
            <input
              type="number"
              step="0.01"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="alert-edit-input"
            />
          </div>
          {dirs.length > 0 && (
            <div className="alert-edit-row">
              <label>{t('alertsPage.direction')}</label>
              <select value={direction} onChange={(e) => setDirection(e.target.value as AlertDirection)} className="alert-edit-input">
                {dirs.map((d) => <option key={d.value} value={d.value}>{t(d.labelKey)}</option>)}
              </select>
            </div>
          )}
          <div className="alert-edit-actions">
            <button className="btn btn--primary btn--sm" onClick={save} disabled={saving}>
              {saving ? t('alertsPage.saving') : t('alertsPage.save')}
            </button>
            <button className="btn btn--ghost btn--sm" onClick={() => setEditing(false)}>{t('alertsPage.cancel')}</button>
          </div>
        </div>
      ) : (
        <div className="alert-card__body">
          <span className="alert-condition">
            {dirLabel} {fmtNumber(alert.threshold, alert.alert_type === 'volume_spike' ? 0 : 2)}{thUnit}
          </span>
          <div className="alert-card__actions">
            {!alert.is_active && (
              <button className="btn btn--ghost btn--sm" onClick={() => onUpdate(alert.id, { is_active: true })}>
                {t('alertsPage.reactivate')}
              </button>
            )}
            <button className="btn btn--ghost btn--sm" onClick={() => setEditing(true)}>{t('alertsPage.edit')}</button>
            <button className="btn btn--danger btn--sm" onClick={() => onDelete(alert.id)}>{t('alertsPage.delete')}</button>
          </div>
        </div>
      )}
    </div>
  )
}

function CreateAlertForm({ onCreated }: { onCreated: () => void }) {
  const { t } = useTranslation()
  const [ticker, setTicker] = useState('')
  const [alertType, setAlertType] = useState<AlertType>('price')
  const [direction, setDirection] = useState<AlertDirection>('above')
  const [threshold, setThreshold] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const dirs = alertType === 'pct_move' ? PCT_DIRS : alertType === 'price' ? PRICE_DIRS : []

  function handleTypeChange(tp: AlertType) {
    setAlertType(tp)
    if (tp === 'price') setDirection('above')
    else if (tp === 'pct_move') setDirection('up')
    else setDirection('above')
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const th = parseFloat(threshold)
    if (isNaN(th) || th <= 0) {
      setError(t('alertsPage.invalidThreshold'))
      return
    }
    setSaving(true)
    setError(null)
    try {
      const body: AlertCreateRequest = {
        ticker: ticker.trim().toUpperCase(),
        alert_type: alertType,
        threshold: th,
        direction: alertType === 'volume_spike' ? 'above' : direction,
      }
      await alertsApi.create(body)
      setTicker('')
      setThreshold('')
      onCreated()
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      setError(typeof msg === 'string' ? msg : t('alertsPage.createError'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="create-alert-form" onSubmit={submit}>
      <h3>{t('alertsPage.newAlert')}</h3>
      <div className="alert-type-selector">
        {TYPE_OPTS.map((o) => (
          <label key={o.value} className={`alert-type-opt${alertType === o.value ? ' active' : ''}`}>
            <input
              type="radio"
              name="alert_type"
              value={o.value}
              checked={alertType === o.value}
              onChange={() => handleTypeChange(o.value)}
            />
            <span className="opt-label">{t(o.labelKey)}</span>
            <span className="opt-hint">{t(o.hintKey)}</span>
          </label>
        ))}
      </div>
      <div className="alert-form-row">
        <div className="field">
          <label>{t('alertsPage.symbol')}</label>
          <input
            type="text"
            value={ticker}
            onChange={(e) => setTicker(e.target.value.toUpperCase())}
            placeholder={t('alertsPage.symbolPlaceholder')}
            maxLength={10}
            required
          />
        </div>
        <div className="field">
          <label>{thresholdLabel(t, alertType)}</label>
          <input
            type="number"
            step="0.01"
            min="0.01"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
            placeholder={thresholdHint(t, alertType)}
            required
          />
        </div>
        {dirs.length > 0 && (
          <div className="field">
            <label>{t('alertsPage.direction')}</label>
            <select value={direction} onChange={(e) => setDirection(e.target.value as AlertDirection)}>
              {dirs.map((d) => <option key={d.value} value={d.value}>{t(d.labelKey)}</option>)}
            </select>
          </div>
        )}
      </div>
      {error && <p className="alerts-err">{error}</p>}
      <button type="submit" className="btn btn--primary" disabled={saving}>
        {saving ? t('alertsPage.creating') : t('alertsPage.create')}
      </button>
    </form>
  )
}

export default function Alerts() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const isPremium = user?.subscription_tier === 'premium'
  const [filterActive, setFilterActive] = useState<'all' | 'active' | 'triggered'>('all')
  const { data: alerts, reload } = useFetch(() => alertsApi.list(), [])

  if (!isPremium) {
    return (
      <div className="alerts-page">
        <div className="premium-gate">
          <h2>{t('alertsPage.premiumTitle')}</h2>
          <p>{t('alertsPage.premiumBody')}</p>
          <Link to="/settings?tab=subscription" className="btn btn--primary">{t('alertsPage.upgrade')}</Link>
        </div>
      </div>
    )
  }

  async function handleUpdate(id: number, patch: { threshold?: number; direction?: AlertDirection; is_active?: boolean }) {
    await alertsApi.update(id, patch)
    reload()
  }

  async function handleDelete(id: number) {
    await alertsApi.remove(id)
    reload()
  }

  const list = alerts ?? []
  const filtered = list.filter((a) => {
    if (filterActive === 'active') return a.is_active
    if (filterActive === 'triggered') return !a.is_active
    return true
  })

  return (
    <div className="alerts-page">
      <div className="page-header">
        <h1>{t('alertsPage.title')}</h1>
        <p className="subtitle">{t('alertsPage.subtitle')}</p>
      </div>

      <CreateAlertForm onCreated={reload} />

      <div className="alerts-list-header">
        <h2>{t('alertsPage.myAlerts', { count: list.length })}</h2>
        <div className="alerts-filter">
          {(['all', 'active', 'triggered'] as const).map((f) => (
            <button
              key={f}
              className={`filter-chip${filterActive === f ? ' active' : ''}`}
              onClick={() => setFilterActive(f)}
            >
              {f === 'all' ? t('alertsPage.filterAll') : f === 'active' ? t('alertsPage.filterActive') : t('alertsPage.filterTriggered')}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 && (
        <p className="alerts-empty">
          {filterActive !== 'all' ? t('alertsPage.emptyFiltered') : t('alertsPage.emptyAll')}
        </p>
      )}
      <div className="alerts-grid">
        {filtered.map((alert) => (
          <AlertCard
            key={alert.id}
            alert={alert}
            onUpdate={handleUpdate}
            onDelete={handleDelete}
          />
        ))}
      </div>
    </div>
  )
}
