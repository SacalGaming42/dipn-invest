import { api } from './api'
import type {
  BillingCycle,
  InvoicesPage,
  Plan,
  Subscription,
  UpgradeRequest,
} from '../types/subscription'

export const subscriptionsApi = {
  plans: () =>
    api.get<Plan[]>('/subscriptions/plans').then((r) => r.data),

  me: () =>
    api.get<Subscription>('/subscriptions/me').then((r) => r.data),

  upgrade: (body: UpgradeRequest) =>
    api.post<Subscription>('/subscriptions/upgrade', body).then((r) => r.data),

  checkout: (body: UpgradeRequest) =>
    api.post<{ url: string }>('/subscriptions/checkout', body).then((r) => r.data),

  changeBillingCycle: (billing_cycle: BillingCycle) =>
    api
      .post<Subscription>('/subscriptions/change-billing-cycle', { billing_cycle })
      .then((r) => r.data),

  downgrade: () =>
    api.post<Subscription>('/subscriptions/downgrade').then((r) => r.data),

  invoices: (page = 1, perPage = 20) =>
    api
      .get<InvoicesPage>('/invoices', { params: { page, per_page: perPage } })
      .then((r) => r.data),

  cancel: (reason: string, comment?: string) =>
    api
      .post<{ effective_at: string; message: string }>('/subscriptions/cancel', { reason, comment })
      .then((r) => r.data),
}
