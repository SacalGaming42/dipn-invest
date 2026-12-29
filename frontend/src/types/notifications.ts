// Mirrors backend/app/api/notifications.py:NotificationResponse
// and backend/app/services/notifications.py:NotificationType.

export type NotificationType =
  | 'price_alert'
  | 'order_filled'
  | 'order_rejected'
  | 'subscription'
  | 'dividend'
  | 'kyc'
  | 'system'

export interface Notification {
  id: number
  type: NotificationType | string
  title: string
  body: string
  read: boolean
  sent_at: string
}

export interface UnreadCount {
  count: number
}
