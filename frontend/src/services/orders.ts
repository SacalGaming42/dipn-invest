import { api } from './api'
import type { Order, PlaceOrderRequest } from '../types/orders'

export const ordersApi = {
  list: (params?: { is_paper?: boolean; status?: string; limit?: number }) =>
    api.get<Order[]>('/orders', { params }).then((r) => r.data),

  place: (body: PlaceOrderRequest) =>
    api.post<Order>('/orders', body).then((r) => r.data),

  cancel: (id: number) =>
    api.delete<void>(`/orders/${id}`).then(() => undefined),

  downloadConfirmationPdf: async (id: number): Promise<void> => {
    const response = await api.get(`/orders/${id}/confirmation.pdf`, { responseType: 'blob' })
    const url = URL.createObjectURL(response.data as Blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `confirmare-ordin-${id}.pdf`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  },
}
