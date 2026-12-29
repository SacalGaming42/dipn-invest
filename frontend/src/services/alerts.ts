import { api } from './api'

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

export interface AlertCreateRequest {
  ticker: string
  alert_type: AlertType
  threshold: number
  direction: AlertDirection
}

export interface AlertUpdateRequest {
  threshold?: number
  direction?: AlertDirection
  is_active?: boolean
}

export const alertsApi = {
  list: () => api.get<Alert[]>('/alerts').then((r) => r.data),

  create: (body: AlertCreateRequest) =>
    api.post<Alert>('/alerts', body).then((r) => r.data),

  update: (id: number, body: AlertUpdateRequest) =>
    api.patch<Alert>(`/alerts/${id}`, body).then((r) => r.data),

  remove: (id: number) => api.delete(`/alerts/${id}`).then(() => undefined),
}
