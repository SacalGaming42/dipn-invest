import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import { useAuthStore } from './auth'

export type TradingMode = 'paper' | 'real'

interface TradingModeState {
  mode: TradingMode
  setMode: (m: TradingMode) => void
}

/**
 * Global trading-mode store. Toggled via the masthead segmented control,
 * persists in localStorage across sessions, default 'paper' since most
 * demo users don't have KYC approved (and thus can't actually use 'real').
 *
 * Widgets/pages that show different data for paper vs real (Dashboard,
 * Portfolio, NewOrder) read from here instead of computing their own
 * default from kyc_status.
 */
export const useTradingMode = create<TradingModeState>()(
  persist(
    (set) => ({
      mode: 'paper',
      setMode: (m) => set({ mode: m }),
    }),
    {
      name: 'dipn-trading-mode',
      storage: createJSONStorage(() => localStorage),
    },
  ),
)

// The persisted mode survives logout, so a previously KYC-approved user's
// 'real' must not leak into the next account on a shared browser.
useAuthStore.subscribe((state, prev) => {
  if (prev.user && !state.user) {
    useTradingMode.getState().setMode('paper')
  }
})

// Convenience selector: true if currently in paper mode. Defends in depth:
// without an approved KYC the answer is always paper, regardless of what a
// stale persisted mode says — order submission relies on this.
export const useIsPaper = (): boolean => {
  const mode = useTradingMode((s) => s.mode)
  const kycApproved = useAuthStore((s) => s.user?.kyc_status === 'approved')
  return mode === 'paper' || !kycApproved
}
