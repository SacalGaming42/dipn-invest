// Mirrors backend/app/api/subscriptions.py.

export type BillingCycle = 'monthly' | 'yearly'

export interface Subscription {
  id: number
  tier: string
  billing_cycle: string
  next_billing_date: string | null
  status: string
  commission_pct: number
  commission_min: number
}

export interface Plan {
  tier: string
  monthly_price: number | null
  yearly_price: number | null
  commission_pct: number
  commission_min: number
  features: string[]
}

export interface Invoice {
  id: number
  amount: number
  issued_at: string
  pdf_path: string | null
}

export interface InvoicesPage {
  items: Invoice[]
  total: number
  page: number
  per_page: number
}

export interface UpgradeRequest {
  billing_cycle: BillingCycle
}
