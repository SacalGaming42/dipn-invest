import { api } from './api'

export interface AdminUserSummary {
  id: number
  email: string
  full_name: string | null
  role: string
  kyc_status: string
  subscription_tier: string
  email_verified: boolean
  is_active: boolean
  account_type: string
  created_at: string
}

export interface AdminOrderSummary {
  id: number
  ticker: string
  order_type: string
  quantity: number
  price: number | null
  status: string
  is_paper: boolean
  created_at: string
}

export interface AdminKycDocSummary {
  id: number
  document_type: string
  original_filename: string
  submitted_at: string
}

export interface AdminSubscriptionSummary {
  tier: string
  billing_cycle: string
  status: string
  next_billing_date: string | null
}

export interface AdminUserReport {
  user: AdminUserSummary
  subscription: AdminSubscriptionSummary | null
  kyc_documents: AdminKycDocSummary[]
  recent_orders: AdminOrderSummary[]
  total_orders: number
  active_sessions: number
}

export const adminApi = {
  listUsers: (page = 1, perPage = 25) =>
    api.get<AdminUserSummary[]>('/admin/users', { params: { page, per_page: perPage } }).then((r) => r.data),

  getUserReport: (userId: number) =>
    api.get<AdminUserReport>(`/admin/users/${userId}/report`).then((r) => r.data),
}
