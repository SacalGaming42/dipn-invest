// Mirrors backend/app/schemas/watchlist.py.

export interface WatchlistItem {
  id: number
  ticker: string
  sort_order: number
}

export interface Watchlist {
  id: number
  name: string
  position: number
  items: WatchlistItem[]
}
