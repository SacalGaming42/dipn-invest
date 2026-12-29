import { useEffect, useState } from 'react'
import { subscriptionsApi } from '../services/subscriptions'
import type { Plan } from '../types/subscription'

// Module-level cache shared across all mounts. /subscriptions/plans is static
// product data — one network round-trip per page-load is plenty.
let cache: Plan[] | null = null
let inflight: Promise<Plan[]> | null = null

// Fallback values mirror the backend constants in subscriptions.py — used
// during the initial fetch and as a fail-open if the endpoint is unreachable
// (e.g. landing page rendered with backend down).
const FALLBACK = {
  premiumMonthly: 34.99,
  premiumYearly: 349.99,
  freeCommissionPct: 0.005,
  freeCommissionMin: 5,
  premiumCommissionPct: 0,
  premiumCommissionMin: 0,
}

export interface PlanPricing {
  premiumMonthly: number
  premiumYearly: number
  freeCommissionPct: number
  freeCommissionMin: number
  premiumCommissionPct: number
  premiumCommissionMin: number
  loaded: boolean
}

export function usePlans(): PlanPricing {
  const [plans, setPlans] = useState<Plan[] | null>(cache)

  useEffect(() => {
    if (plans) return
    if (!inflight) {
      inflight = subscriptionsApi
        .plans()
        .then((p) => {
          cache = p
          return p
        })
        .catch((err) => {
          inflight = null
          throw err
        })
    }
    let cancelled = false
    inflight.then((p) => {
      if (!cancelled) setPlans(p)
    }).catch(() => {
      // Swallow — caller stays on fallback values.
    })
    return () => {
      cancelled = true
    }
  }, [plans])

  if (!plans) {
    return { ...FALLBACK, loaded: false }
  }
  const free = plans.find((p) => p.tier === 'free')
  const premium = plans.find((p) => p.tier === 'premium')
  return {
    premiumMonthly: premium?.monthly_price ?? FALLBACK.premiumMonthly,
    premiumYearly: premium?.yearly_price ?? FALLBACK.premiumYearly,
    freeCommissionPct: free?.commission_pct ?? FALLBACK.freeCommissionPct,
    freeCommissionMin: free?.commission_min ?? FALLBACK.freeCommissionMin,
    premiumCommissionPct: premium?.commission_pct ?? FALLBACK.premiumCommissionPct,
    premiumCommissionMin: premium?.commission_min ?? FALLBACK.premiumCommissionMin,
    loaded: true,
  }
}
