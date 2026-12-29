// Mirrors backend/app/schemas/account.py.

export interface Session {
  id: number
  user_agent: string | null
  ip_address: string | null
  created_at: string
  last_used_at: string
  expires_at: string
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
}

export interface ChangeEmailRequest {
  new_email: string
  password: string
}

export interface DeleteAccountRequest {
  email: string
  password: string
  totp_code?: string | null
}

export interface MfaSetupResponse {
  secret: string
  otpauth_uri: string
}
