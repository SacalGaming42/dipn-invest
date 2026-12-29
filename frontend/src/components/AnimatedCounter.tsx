import { useEffect, useRef, useState } from 'react'

interface AnimatedCounterProps {
  target: number
  durationMs?: number
  /** ro-RO grouping ("12 480") on by default. Pass false for raw digits. */
  group?: boolean
  /** Decimal places when target isn't an integer. */
  decimals?: number
  /** Suffix glued to the number (e.g. "K" or "M"). */
  suffix?: string
  className?: string
}

function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3)
}

function format(value: number, decimals: number, group: boolean): string {
  if (!group) return decimals > 0 ? value.toFixed(decimals) : Math.round(value).toString()
  return value.toLocaleString('ro-RO', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

/**
 * Counts up from 0 to `target` once the element scrolls into view. Respects
 * prefers-reduced-motion by skipping the animation. Render-cheap — a single
 * setState per animation frame and only while visible.
 */
function AnimatedCounter({
  target,
  durationMs = 1500,
  group = true,
  decimals = 0,
  suffix,
  className,
}: AnimatedCounterProps) {
  const ref = useRef<HTMLSpanElement>(null)
  const [value, setValue] = useState(0)
  const startedRef = useRef(false)

  useEffect(() => {
    const el = ref.current
    if (!el) return

    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

    if (reduced) {
      setValue(target)
      return
    }

    const io = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting && !startedRef.current) {
            startedRef.current = true
            const start = performance.now()
            const tick = (now: number) => {
              const elapsed = now - start
              const t = Math.min(1, elapsed / durationMs)
              setValue(target * easeOutCubic(t))
              if (t < 1) requestAnimationFrame(tick)
            }
            requestAnimationFrame(tick)
            io.disconnect()
            return
          }
        }
      },
      { threshold: 0.4 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [target, durationMs])

  return (
    <span ref={ref} className={className}>
      {format(value, decimals, group)}
      {suffix}
    </span>
  )
}

export default AnimatedCounter
