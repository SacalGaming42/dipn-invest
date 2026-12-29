import { api } from './api'
import type {
  LoginRequest,
  LoginResponse,
  MfaLoginRequest,
  RefreshRequest,
  RegisterRequest,
  TermsResponse,
  TokenResponse,
  User,
} from '../types/auth'

export const authApi = {
  register: (body: RegisterRequest) =>
    api.post<User>('/auth/register', body).then((r) => r.data),

  getTerms: () => api.get<TermsResponse>('/auth/terms').then((r) => r.data),

  resendVerification: () =>
    api.post<void>('/auth/resend-verification').then(() => undefined),

  login: (body: LoginRequest) =>
    api.post<LoginResponse>('/auth/login', body).then((r) => r.data),

  loginMfa: (body: MfaLoginRequest) =>
    api.post<TokenResponse>('/auth/login/mfa', body).then((r) => r.data),

  refresh: (body: RefreshRequest) =>
    api.post<TokenResponse>('/auth/refresh', body).then((r) => r.data),

  googleStart: () =>
    api.get<{ url: string }>('/auth/oauth/google/start').then((r) => r.data),

  googleCallback: (code: string, state: string) =>
    api
      .post<TokenResponse>('/auth/oauth/google/callback', { code, state })
      .then((r) => r.data),

  logout: () => api.post<void>('/auth/logout').then(() => undefined),

  me: () => api.get<User>('/auth/me').then((r) => r.data),

  updateProfile: (body: {
    full_name?: string | null
    language?: 'ro' | 'en' | null
    dark_mode?: boolean | null
  }) => api.patch<User>('/auth/me', body).then((r) => r.data),
}
