import { api } from './api'
import type { Watchlist } from '../types/watchlist'

export const watchlistsApi = {
  list: () => api.get<Watchlist[]>('/watchlists').then((r) => r.data),

  create: (name: string) =>
    api.post<Watchlist>('/watchlists', { name }).then((r) => r.data),

  rename: (id: number, name: string) =>
    api.patch<Watchlist>(`/watchlists/${id}`, { name }).then((r) => r.data),

  remove: (id: number) =>
    api.delete<void>(`/watchlists/${id}`).then(() => undefined),

  addTicker: (id: number, ticker: string) =>
    api.post<void>(`/watchlists/${id}/items`, { ticker }).then(() => undefined),

  removeItem: (id: number, itemId: number) =>
    api.delete<void>(`/watchlists/${id}/items/${itemId}`).then(() => undefined),

  reorderItems: (id: number, order: number[]) =>
    api.patch<void>(`/watchlists/${id}/items/reorder`, { order }).then(() => undefined),

  reorderWatchlists: (order: number[]) =>
    api.patch<void>('/watchlists/reorder', { order }).then(() => undefined),
}
