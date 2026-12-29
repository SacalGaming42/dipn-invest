import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { marketApi } from '../services/market'
import type { SessionStatus } from '../types/market'

const REFRESH_MS = 60_000
const TICK_MS = 1_000

function formatCountdown(targetIso: string): string {
  const target = new Date(targetIso).getTime()
  const diff = Math.max(0, target - Date.now())
  const totalSec = Math.floor(diff / 1000)
  const h = Math.floor(totalSec / 3600)
  const m = Math.floor((totalSec % 3600) / 60)
  const s = totalSec % 60
  if (h > 0) return `${h}h ${m.toString().padStart(2, '0')}m`
  if (m > 0) return `${m}m ${s.toString().padStart(2, '0')}s`
  return `${s}s`
}

function formatClock(iso: string, locale: string): string {
  return new Date(iso).toLocaleTimeString(locale, {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Europe/Bucharest',
  })
}

function SessionStatusPill() {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const [status, setStatus] = useState<SessionStatus | null>(null)
  const [error, setError] = useState(false)
  const [, forceTick] = useState(0)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    async function load() {
      try {
        const data = await marketApi.getSessionStatus()
        if (mounted.current) {
          setStatus(data)
          setError(false)
        }
      } catch {
        if (mounted.current) setError(true)
      }
    }
    load()
    const poll = window.setInterval(load, REFRESH_MS)
    const tick = window.setInterval(() => forceTick((n) => n + 1), TICK_MS)
    return () => {
      mounted.current = false
      window.clearInterval(poll)
      window.clearInterval(tick)
    }
  }, [])

  if (error || !status) {
    return (
      <span className="session-pill session-pill--unknown" title={t('sessionPill.unknownTitle')}>
        <span className="session-pill__dot" /> {t('sessionPill.unknown')}
      </span>
    )
  }

  if (status.state === 'open') {
    return (
      <span
        className="session-pill session-pill--open"
        title={t('sessionPill.openTitle', { time: formatClock(status.next_close, locale) })}
      >
        <span className="session-pill__dot" />
        {t('sessionPill.open')} <span className="session-pill__hint">{t('sessionPill.closesIn', { time: formatCountdown(status.next_close) })}</span>
      </span>
    )
  }

  if (status.state === 'pre-market') {
    return (
      <span
        className="session-pill session-pill--pre"
        title={t('sessionPill.preTitle', { time: formatClock(status.next_open, locale) })}
      >
        <span className="session-pill__dot" />
        {t('sessionPill.preMarket')} <span className="session-pill__hint">{t('sessionPill.opensIn', { time: formatCountdown(status.next_open) })}</span>
      </span>
    )
  }

  const closedReason = status.holiday_name ?? t('sessionPill.closedReasonWeekend')
  return (
    <span
      className="session-pill session-pill--closed"
      title={t('sessionPill.closedTitle', { reason: closedReason, time: formatClock(status.next_open, locale) })}
    >
      <span className="session-pill__dot" />
      {t('sessionPill.closed')} <span className="session-pill__hint">{t('sessionPill.opensIn', { time: formatCountdown(status.next_open) })}</span>
    </span>
  )
}

export default SessionStatusPill
