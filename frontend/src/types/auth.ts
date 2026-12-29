// Mirrors backend/app/schemas/auth.py exactly. Keep in sync with Dev A.

// Matches the kyc_status_enum in backend/app/models/users.py.
export type KycStatus = 'pending' | 'submitted' | 'approved' | 'rejected'
export type SubscriptionTier = 'free' | 'premium'

export type UserRole = 'user' | 'qa' | 'admin'

export type AccountType = 'individual' | 'company' | 'agency'

export interface User {
  id: number
  email: string
  full_name: string | null
  role?: UserRole
  account_type?: AccountType
  kyc_status: KycStatus
  subscription_tier: SubscriptionTier
  mfa_enabled: boolean
  language: string
  dark_mode: boolean
  email_verified?: boolean
  terms_accepted?: boolean
  terms_accepted_at?: string | null
  created_at: string // ISO 8601
}

export interface RegisterRequest {
  email: string
  password: string
  full_name?: string | null
  terms_accepted: boolean
}

export interface TermsResponse {
  version: string
  effective_date: string
  url: string
}

export interface LoginRequest {
  email: string
  password: string
}

export interface MfaLoginRequest {
  temp_token: string
  totp_code: string
}

export interface RefreshRequest {
  refresh_token: string
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
}

export interface MfaRequiredResponse {
  mfa_required: true
  temp_token: string
}

export type LoginResponse = TokenResponse | MfaRequiredResponse

export function isMfaRequired(r: LoginResponse): r is MfaRequiredResponse {
  return (r as MfaRequiredResponse).mfa_required === true
}

export interface ApiError {
  detail:
    | string
    | { error: string; code?: string }
    | Array<{ loc?: Array<string | number>; msg: string; type: string }>
}
