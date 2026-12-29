import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import axios from 'axios'
import {
  setAccessToken,
  setRefreshToken,
  setOnUnauthorized,
  setOnTokensRefreshed,
} from '../services/api'
import { authApi } from '../services/auth'
import {
  isMfaRequired,
  type LoginRequest,
  type LoginResponse,
  type RegisterRequest,
  type TokenResponse,
  type User,
} from '../types/auth'

type Status = 'idle' | 'authenticating' | 'authenticated' | 'mfa-required'

interface AuthState {
  user: User | null
  // Access token is intentionally kept off this interface — only in api.ts memory.
  // refreshToken IS in state because Zustand persist needs it.
  refreshToken: string | null
  tempToken: string | null
  status: Status
  hydrated: boolean

  // Actions
  login: (body: LoginRequest) => Promise<LoginResponse>
  loginMfa: (totpCode: string) => Promise<void>
  loginWithTokens: (tokens: TokenResponse) => Promise<void>
  register: (body: RegisterRequest) => Promise<User>
  logout: () => Promise<void>
  loadProfile: () => Promise<void>
  hydrate: () => Promise<void>
  clear: () => void
}

function applyTokens(tokens: TokenResponse): void {
  setAccessToken(tokens.access_token)
  setRefreshToken(tokens.refresh_token)
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      refreshToken: null,
      tempToken: null,
      status: 'idle',
      hydrated: false,

      login: async (body) => {
        set({ status: 'authenticating' })
        try {
          const res = await authApi.login(body)
          if (isMfaRequired(res)) {
            set({ status: 'mfa-required', tempToken: res.temp_token })
          } else {
            applyTokens(res)
            set({ refreshToken: res.refresh_token })
            await get().loadProfile()
            set({ status: 'authenticated', tempToken: null })
          }
          return res
        } catch (err) {
          set({ status: 'idle' })
          throw err
        }
      },

      loginWithTokens: async (tokens) => {
        applyTokens(tokens)
        set({ refreshToken: tokens.refresh_token, tempToken: null })
        await get().loadProfile()
        set({ status: 'authenticated' })
      },

      loginMfa: async (totpCode) => {
        const tempToken = get().tempToken
        if (!tempToken) throw new Error('No MFA temp token in store')
        const tokens = await authApi.loginMfa({ temp_token: tempToken, totp_code: totpCode })
        applyTokens(tokens)
        set({ refreshToken: tokens.refresh_token, tempToken: null })
        await get().loadProfile()
        set({ status: 'authenticated' })
      },

      register: async (body) => {
        return authApi.register(body)
      },

      logout: async () => {
        try {
          await authApi.logout()
        } catch {
          // ignore — local cleanup runs regardless
        }
        get().clear()
      },

      loadProfile: async () => {
        const user = await authApi.me()
        set({ user })
      },

      // Called once on app boot. If we have a persisted refresh token,
      // exchange it for a fresh access token and fetch /auth/me.
      hydrate: async () => {
        const stored = get().refreshToken
        if (!stored) {
          set({ hydrated: true })
          return
        }
        setRefreshToken(stored)
        try {
          const tokens = await authApi.refresh({ refresh_token: stored })
          applyTokens(tokens)
          set({ refreshToken: tokens.refresh_token })
          const user = await authApi.me()
          set({ user, status: 'authenticated' })
        } catch (err) {
          // Only a rejected token means the session is dead. A network blip /
          // backend hiccup at boot must not wipe the persisted refresh token.
          const status = axios.isAxiosError(err) ? err.response?.status : undefined
          if (status === 401 || status === 403) {
            get().clear()
          }
        } finally {
          set({ hydrated: true })
        }
      },

      clear: () => {
        setAccessToken(null)
        setRefreshToken(null)
        // Per-user residue on shared machines: chat history can contain
        // portfolio details, and a stale 'real' trading mode must not carry
        // over to the next login (tradingMode also resets via its own
        // auth-store subscription; removing the persisted copy covers the
        // next page load).
        try {
          localStorage.removeItem('dipn-ai-chat-history')
          localStorage.removeItem('dipn-trading-mode')
        } catch {
          // storage unavailable — nothing to clean
        }
        set({
          user: null,
          refreshToken: null,
          tempToken: null,
          status: 'idle',
        })
      },
    }),
    {
      name: 'dipn-auth',
      storage: createJSONStorage(() => localStorage),
      // Only persist the refresh token. Everything else is derived/transient.
      partialize: (state) => ({ refreshToken: state.refreshToken }),
    },
  ),
)

// Wire up the 401 handler so axios can trigger a hard reset when refresh fails.
setOnUnauthorized(() => {
  useAuthStore.getState().clear()
  if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
    window.location.assign('/login')
  }
})

// Persist the rotated token pair after every silent refresh — the backend
// revokes the old refresh token on rotation (and revokes the whole session
// family if a revoked one is replayed), so localStorage must stay current.
setOnTokensRefreshed((tokens) => {
  useAuthStore.setState({ refreshToken: tokens.refresh_token })
})
