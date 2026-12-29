import { api } from './api'
import type { Notification, UnreadCount } from '../types/notifications'

export const notificationsApi = {
  list: (params?: { limit?: number; unread_only?: boolean }) =>
    api
      .get<Notification[]>('/notifications', { params })
      .then((r) => r.data),

  unreadCount: () =>
    api.get<UnreadCount>('/notifications/unread-count').then((r) => r.data),

  markRead: (id: number) =>
    api.patch<void>(`/notifications/${id}/read`).then(() => undefined),

  markAllRead: () =>
    api.patch<void>('/notifications/read-all').then(() => undefined),
}
