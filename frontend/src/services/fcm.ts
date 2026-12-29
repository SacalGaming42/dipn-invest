import { api } from './api'
import type { FcmDevice, FcmDeviceRegister } from '../types/fcm'

/**
 * Wraps the backend FCM device-registration endpoints (#285).
 *
 * Used by Settings → Notificări once a Firebase project is provisioned
 * for this instance. Until then the Settings tab keeps this service idle
 * (only `list` is called — and even that just confirms the empty state).
 */
export const fcmApi = {
  list: () => api.get<FcmDevice[]>('/notifications/devices').then((r) => r.data),

  register: (body: FcmDeviceRegister) =>
    api.post<FcmDevice>('/notifications/devices', body).then((r) => r.data),

  remove: (id: number) =>
    api.delete<void>(`/notifications/devices/${id}`).then(() => undefined),
}
