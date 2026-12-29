import { api } from './api'
import type {
  ChangeEmailRequest,
  ChangePasswordRequest,
  DeleteAccountRequest,
  Session,
} from '../types/account'

export const accountApi = {
  changePassword: (body: ChangePasswordRequest) =>
    api.post<void>('/auth/me/change-password', body).then(() => undefined),

  changeEmail: (body: ChangeEmailRequest) =>
    api.post<void>('/auth/me/change-email', body).then(() => undefined),

  listSessions: () =>
    api.get<Session[]>('/auth/me/sessions').then((r) => r.data),

  revokeSession: (id: number) =>
    api.delete<void>(`/auth/me/sessions/${id}`).then(() => undefined),

  revokeAllSessions: () =>
    api.delete<void>('/auth/me/sessions').then(() => undefined),

  resendVerification: () =>
    api.post<void>('/auth/resend-verification').then(() => undefined),

  deleteAccount: (body: DeleteAccountRequest) =>
    api.delete<void>('/auth/me', { data: body }).then(() => undefined),

  forgotPassword: (email: string) =>
    api.post<void>('/auth/forgot-password', { email }).then(() => undefined),

  resetPassword: (token: string, new_password: string) =>
    api
      .post<void>('/auth/reset-password', { token, new_password })
      .then(() => undefined),
}
