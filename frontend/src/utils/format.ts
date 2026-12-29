/**
 * Romanian-locale formatters used across the dashboard / market views.
 *
 * Tabular numerics + 2 decimals by default. Pass `dec` to widen for
 * sub-RON pricing (BVB prices like 0,612 want 3 decimals).
 */
export function fmtMoney(n: number, dec = 2): string {
  return n.toLocaleString('ro-RO', {
    minimumFractionDigits: dec,
    maximumFractionDigits: dec,
  }) + ' RON'
}

export function fmtNumber(n: number, dec = 2): string {
  return n.toLocaleString('ro-RO', {
    minimumFractionDigits: dec,
    maximumFractionDigits: dec,
  })
}

export function fmtPercent(n: number, dec = 2): string {
  const sign = n > 0 ? '+' : ''
  return `${sign}${n.toFixed(dec)}%`
}

export function fmtPrice(n: number): string {
  return fmtNumber(n, n < 5 ? 3 : 2)
}

/**
 * Formats a market-cap-style RON figure with sensible scale-down:
 *   1,234,567,890   →  "1,23 mld RON"
 *   456,789,012     →  "457 mil RON"
 *   12,345          →  "12.345 RON"
 * Used by the company profile for market cap, revenue, net income.
 */
export function fmtMarketCap(n: number | null): string {
  if (n == null) return '—'
  if (n >= 1_000_000_000) {
    return `${(n / 1_000_000_000).toFixed(2).replace('.', ',')} mld RON`
  }
  if (n >= 1_000_000) {
    return `${(n / 1_000_000).toFixed(0)} mil RON`
  }
  return `${fmtNumber(n, 0)} RON`
}

export function fmtRelativeTime(iso: string): string {
  const then = new Date(iso).getTime()
  const now = Date.now()
  const sec = Math.floor((now - then) / 1000)
  if (sec < 60) return `${sec}s`
  const min = Math.floor(sec / 60)
  if (min < 60) return `${min}m`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr}h`
  const day = Math.floor(hr / 24)
  if (day < 7) return `${day}z`
  return new Date(iso).toLocaleDateString('ro-RO', { day: '2-digit', month: 'short' })
}
