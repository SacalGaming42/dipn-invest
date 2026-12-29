import axios, {
  AxiosError,
  AxiosHeaders,
  type InternalAxiosRequestConfig,
} from 'axios'
import type { TokenResponse } from '../types/auth'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

// In-memory token registry. Access token NEVER touches localStorage.
// Refresh token is set here AND persisted by the auth store (separate concern).
let accessToken: string | null = null
let refreshToken: string | null = null
let onUnauthorized: (() => void) | null = null
let onTokensRefreshed: ((tokens: TokenResponse) => void) | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}
export function setRefreshToken(token: string | null): void {
  refreshToken = token
}
export function getAccessToken(): string | null {
  return accessToken
}
export function getRefreshToken(): string | null {
  return refreshToken
}
export function setOnUnauthorized(cb: (() => void) | null): void {
  onUnauthorized = cb
}
export function setOnTokensRefreshed(cb: ((tokens: TokenResponse) => void) | null): void {
  onTokensRefreshed = cb
}

export const api = axios.create({
  baseURL: BASE_URL,
  timeout: 15_000,
  headers: { 'Content-Type': 'application/json' },
})

// ─── Request interceptor: attach Bearer token ───
api.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers = config.headers ?? new AxiosHeaders()
    config.headers.set('Authorization', `Bearer ${accessToken}`)
  }
  return config
})

// ─── Response interceptor: refresh on 401, dedupe in-flight refreshes ───
interface RetriableConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

let refreshInFlight: Promise<string | null> | null = null

// Resolves to the new access token, null when the refresh token was rejected
// (401/403 — session is genuinely dead), and THROWS on transient failures
// (network blip, 5xx) so callers don't destroy a valid session over wifi loss.
async function performRefresh(): Promise<string | null> {
  if (!refreshToken) return null
  try {
    // Use a bare axios call to avoid the interceptor recursion.
    const { data } = await axios.post<TokenResponse>(
      `${BASE_URL}/auth/refresh`,
      { refresh_token: refreshToken },
      { headers: { 'Content-Type': 'application/json' } },
    )
    accessToken = data.access_token
    refreshToken = data.refresh_token
    // The backend rotates the refresh token on every use — the persisted copy
    // (auth store → localStorage) must follow, or the next page reload sends
    // an already-revoked token and the user gets logged out.
    onTokensRefreshed?.(data)
    return accessToken
  } catch (err) {
    const status = axios.isAxiosError(err) ? err.response?.status : undefined
    if (status === 401 || status === 403) return null
    throw err
  }
}

/** Shared, deduped refresh — also used by non-axios callers (SSE streaming). */
export async function refreshNow(): Promise<string | null> {
  if (!refreshInFlight) {
    refreshInFlight = performRefresh().finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

api.interceptors.response.use(
  (resp) => resp,
  async (error: AxiosError) => {
    const original = error.config as RetriableConfig | undefined
    if (!original || error.response?.status !== 401 || original._retry) {
      return Promise.reject(error)
    }
    // Don't try to refresh the refresh call itself.
    if (original.url?.endsWith('/auth/refresh')) {
      return Promise.reject(error)
    }
    if (!refreshToken) {
      onUnauthorized?.()
      return Promise.reject(error)
    }
    original._retry = true

    let newToken: string | null
    try {
      newToken = await refreshNow()
    } catch {
      // Transient refresh failure — surface the original error, keep session.
      return Promise.reject(error)
    }
    if (!newToken) {
      onUnauthorized?.()
      return Promise.reject(error)
    }
    original.headers = original.headers ?? new AxiosHeaders()
    original.headers.set('Authorization', `Bearer ${newToken}`)
    return api.request(original)
  },
)
