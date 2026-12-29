import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { notificationsApi } from '../services/notifications'
import type { Notification } from '../types/notifications'

const POLL_INTERVAL_MS = 30_000

function buildTimeAgo(t: (key: string) => string, locale: string) {
  return function timeAgo(iso: string): string {
    const then = new Date(iso).getTime()
    if (Number.isNaN(then)) return ''
    const diffSec = Math.max(0, Math.floor((Date.now() - then) / 1000))
    if (diffSec < 60) return `${diffSec}s`
    const diffMin = Math.floor(diffSec / 60)
    if (diffMin < 60) return `${diffMin}m`
    const diffH = Math.floor(diffMin / 60)
    if (diffH < 24) return `${diffH}h`
    const diffD = Math.floor(diffH / 24)
    if (diffD < 7) return diffD === 1 ? t('notif.yesterday') : `${diffD}z`
    return new Date(iso).toLocaleDateString(locale, { day: '2-digit', month: 'short' })
  }
}

function routeForType(type: string): string | null {
  switch (type) {
    case 'order_filled':
    case 'order_rejected':
      return '/portfolio'
    case 'dividend':
      return '/portfolio'
    case 'price_alert':
      return '/alerts'
    case 'subscription':
      return '/settings?tab=subscription'
    case 'kyc':
      return '/kyc'
    case 'system':
    default:
      return null
  }
}

function NotificationsDropdown() {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const timeAgo = buildTimeAgo(t, locale)
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<Notification[]>([])
  const [unread, setUnread] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  // Initial badge fetch + polling. The list itself only loads when the user
  // opens the dropdown (cheaper for the user, fewer round-trips per tab).
  useEffect(() => {
    let cancelled = false
    function tick() {
      notificationsApi
        .unreadCount()
        .then(({ count }) => {
          if (!cancelled) setUnread(count)
        })
        // Silently ignore — the bell badge is non-critical, don't spam the user.
        .catch(() => {})
    }
    tick()
    const t = window.setInterval(tick, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      window.clearInterval(t)
    }
  }, [])

  const refreshList = useCallback(() => {
    setLoading(true)
    setError(null)
    notificationsApi
      .list({ limit: 10 })
      .then((data) => {
        setItems(data)
        setUnread(data.filter((n) => !n.read).length)
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : t('notif.errorUnknown'))
      })
      .finally(() => setLoading(false))
  }, [])

  const refreshCount = useCallback(() => {
    notificationsApi
      .unreadCount()
      .then(({ count }) => setUnread(count))
      .catch(() => {})
  }, [])

  // Click-outside-to-close
  useEffect(() => {
    if (!open) return
    function onClick(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [open])

  function handleToggle() {
    const next = !open
    setOpen(next)
    if (next) void refreshList()
  }

  async function handleItemClick(n: Notification) {
    if (!n.read) {
      // Optimistic — flip the row, then call API. On failure we silently leave
      // the optimistic state (next poll will reconcile).
      setItems((all) => all.map((it) => (it.id === n.id ? { ...it, read: true } : it)))
      setUnread((c) => Math.max(0, c - 1))
      try {
        await notificationsApi.markRead(n.id)
      } catch {
        // ignore — list will reconcile on next open
      }
    }
    const target = routeForType(n.type)
    if (target) {
      setOpen(false)
      navigate(target)
    }
  }

  async function handleMarkAll() {
    if (unread === 0) return
    const prevItems = items
    setItems((all) => all.map((it) => ({ ...it, read: true })))
    setUnread(0)
    try {
      await notificationsApi.markAllRead()
    } catch {
      setItems(prevItems)
      void refreshCount()
    }
  }

  return (
    <div className="notif-wrap" ref={wrapRef}>
      <button
        type="button"
        className="tool-btn"
        aria-label={t('notif.bellAria')}
        aria-expanded={open}
        onClick={handleToggle}
      >
        <svg viewBox="0 0 24 24">
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.73 21a2 2 0 0 1-3.46 0" />
        </svg>
        {unread > 0 && <span className="badge">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="notif-dropdown open">
          <header>
            <span>{t('notif.title')}</span>
            <button
              type="button"
              className="notif-mark-all"
              onClick={() => void handleMarkAll()}
              disabled={unread === 0}
            >
              {t('notif.markAll')}
            </button>
          </header>
          {loading && items.length === 0 && (
            <div className="notif-item read">
              <div className="body">
                <span>{t('notif.loading')}</span>
              </div>
            </div>
          )}
          {error && (
            <div className="notif-item read">
              <div className="body">
                <strong>{t('notif.errorTitle')}</strong>
                <span>{error}</span>
              </div>
            </div>
          )}
          {!loading && !error && items.length === 0 && (
            <div className="notif-item read">
              <div className="body">
                <strong>{t('notif.emptyTitle')}</strong>
                <span>{t('notif.emptyBody')}</span>
              </div>
            </div>
          )}
          {items.map((n) => (
            <button
              type="button"
              key={n.id}
              className={`notif-item ${n.read ? 'read' : ''}`}
              onClick={() => void handleItemClick(n)}
            >
              <div className="dot" />
              <div className="body">
                <strong>{n.title}</strong>
                <span>{n.body}</span>
              </div>
              <time>{timeAgo(n.sent_at)}</time>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default NotificationsDropdown
