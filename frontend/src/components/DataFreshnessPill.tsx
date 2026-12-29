import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { marketApi, type DataFreshness } from '../services/market'

// Polls `/market/data-freshness` on mount + every 60s. The fetch is
// best-effort: if it errors (offline, public-page render before login,
// etc.) we silently fall back to the cold "delayed 15min" text so the
// pill never goes blank.
const POLL_INTERVAL_MS = 60_000
const FRESH_WINDOW_MS = 2 * 60 * 60 * 1000  // 2h — matches the backend TTL

function DataFreshnessPill() {
  const { t, i18n } = useTranslation()
  const [freshness, setFreshness] = useState<DataFreshness | null>(null)
  const cancelledRef = useRef(false)

  useEffect(() => {
    cancelledRef.current = false

    async function load() {
      try {
        const data = await marketApi.dataFreshness()
        if (!cancelledRef.current) {
          setFreshness(data)
        }
      } catch {
        // Network blip / unauthorized on a public page — keep the
        // previous value (or null if first load) so the cold fallback
        // text renders.
      }
    }

    void load()
    const id = window.setInterval(load, POLL_INTERVAL_MS)
    return () => {
      cancelledRef.current = true
      window.clearInterval(id)
    }
  }, [])

  const [now, setNow] = useState(Date.now)
  useEffect(() => { setNow(Date.now()) }, [freshness])

  const fresh =
    freshness?.last_updated_at !== null &&
    freshness?.last_updated_at !== undefined &&
    freshness.source === 'bvb_scrape' &&
    now - new Date(freshness.last_updated_at).getTime() < FRESH_WINDOW_MS

  if (fresh && freshness?.last_updated_at) {
    const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
    const formatted = new Intl.DateTimeFormat(locale, {
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date(freshness.last_updated_at))
    return (
      <span>
        {t('masthead.dataLabel')} ·{' '}
        <strong>{t('masthead.updatedAt', { time: formatted })}</strong> ·{' '}
        <small>{t('masthead.delay15')}</small>
      </span>
    )
  }

  // Fallback: the original "delayed 15min" copy.
  return (
    <span>
      {t('masthead.dataLabel')} · <strong>{t('masthead.delayed15')}</strong>
    </span>
  )
}

export default DataFreshnessPill
