import { api } from './api'
import type { MfaSetupResponse } from '../types/account'

export const mfaApi = {
  setup: () =>
    api.post<MfaSetupResponse>('/mfa/setup', {}).then((r) => r.data),

  verify: (totp_code: string) =>
    api.post<void>('/mfa/verify', { totp_code }).then(() => undefined),

  disable: (password: string, totp_code: string) =>
    api
      .post<void>('/mfa/disable', { password, totp_code })
      .then(() => undefined),
}
