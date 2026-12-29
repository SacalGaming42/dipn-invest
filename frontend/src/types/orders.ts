// Mirrors backend/app/schemas/orders.py.

export type OrderType = 'buy' | 'sell'
export type OrderValidity = 'day' | 'gtc'
export type OrderStatus =
  | 'pending'
  | 'submitted'
  | 'executed'
  | 'cancelled'
  | 'rejected'

export interface Order {
  id: number
  user_id: number
  ticker: string
  order_type: OrderType | string
  quantity: number
  price: number | null
  status: OrderStatus | string
  validity: OrderValidity | string
  is_paper: boolean
  goldring_order_id: string | null
  created_at: string
  updated_at: string | null
}

export interface PlaceOrderRequest {
  ticker: string
  order_type: OrderType
  quantity: number
  price?: number | null
  validity?: OrderValidity
  is_paper?: boolean
}
