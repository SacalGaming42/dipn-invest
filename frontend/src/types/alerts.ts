// Mirrors backend/app/api/price_alerts.py:AlertResponse + AlertCreate + AlertUpdate.

export type AlertType = 'price' | 'pct_move' | 'volume_spike'
export type AlertDirection = 'above' | 'below' | 'up' | 'down' | 'either'

export interface Alert {
  id: number
  ticker: string
  alert_type: AlertType
  threshold: number
  direction: AlertDirection
  is_active: boolean
  triggered_at: string | null
}

export interface AlertCreate {
  ticker: string
  alert_type?: AlertType
  threshold: number
  direction: AlertDirection
}

export interface AlertUpdate {
  threshold?: number
  direction?: AlertDirection
  is_active?: boolean
}
