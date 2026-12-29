import { useCallback, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import AlertQuickModal from '../components/AlertQuickModal'
import { useFetch } from '../hooks/useFetch'
import { alertsApi } from '../services/alerts'
import { marketApi } from '../services/market'
import { watchlistsApi } from '../services/watchlists'
import { useAuthStore } from '../store/auth'
import { fmtNumber, fmtPercent, fmtPrice } from '../utils/format'
import type { Alert } from '../types/alerts'
import type { Quote } from '../types/market'
import type { Watchlist as WatchlistT, WatchlistItem } from '../types/watchlist'

function Watchlist() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const isPremium = user?.subscription_tier === 'premium'

  const watchlistsFetch = useFetch(() => watchlistsApi.list())
  const tickersFetch = useFetch(() => marketApi.listTickers())
  // Premium only — backend returns 403 on list for free tier, swallow gracefully.
  const alertsFetch = useFetch<Alert[]>(
    () => (isPremium ? alertsApi.list() : Promise.resolve<Alert[]>([])),
    [isPremium],
  )

  const watchlists = watchlistsFetch.data ?? []
  const activeAlertByTicker = useMemo(() => {
    const map = new Map<string, Alert>()
    for (const a of alertsFetch.data ?? []) {
      // Show only active alerts on the row. Triggered ones live on /alerts.
      if (a.is_active) map.set(a.ticker, a)
    }
    return map
  }, [alertsFetch.data])
  const tickers: Quote[] = useMemo(
    () => tickersFetch.data?.items ?? [],
    [tickersFetch.data],
  )
  const quoteByTicker = useMemo(() => {
    const map = new Map<string, Quote>()
    for (const q of tickers) map.set(q.ticker, q)
    return map
  }, [tickers])

  const [activeId, setActiveId] = useState<number | null>(null)
  const active: WatchlistT | null =
    watchlists.find((w) => w.id === activeId) ?? watchlists[0] ?? null

  // Toolbar state
  const [newName, setNewName] = useState('')
  const [creating, setCreating] = useState(false)
  const [renamingId, setRenamingId] = useState<number | null>(null)
  const [renameValue, setRenameValue] = useState('')

  // Add-ticker state (inline typeahead)
  const [tickerQuery, setTickerQuery] = useState('')
  const [adding, setAdding] = useState(false)

  // Drag state for items within a watchlist
  const [dragId, setDragId] = useState<number | null>(null)

  // Alert modal state — open against one ticker at a time. existingAlert tells
  // the modal whether to render in create or edit mode.
  const [alertModal, setAlertModal] = useState<{
    ticker: string
    currentPrice: number | null
    existingAlert: Alert | null
  } | null>(null)

  const [dragTabId, setDragTabId] = useState<number | null>(null)

  const reload = useCallback(async () => {
    await watchlistsFetch.reload()
  }, [watchlistsFetch])

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault()
    const name = newName.trim()
    if (!name) return
    setCreating(true)
    try {
      const created = await watchlistsApi.create(name)
      setNewName('')
      await reload()
      setActiveId(created.id)
    } catch (err) {
      alert(t('watchlist.createFailed') + (err instanceof Error ? err.message : String(err)))
    } finally {
      setCreating(false)
    }
  }

  async function handleRename(id: number) {
    const name = renameValue.trim()
    if (!name) return
    try {
      await watchlistsApi.rename(id, name)
      setRenamingId(null)
      setRenameValue('')
      await reload()
    } catch (err) {
      alert(t('watchlist.renameFailed') + (err instanceof Error ? err.message : String(err)))
    }
  }

  async function handleDelete(id: number) {
    const target = watchlists.find((w) => w.id === id)
    if (!confirm(t('watchlist.confirmDelete', { name: target?.name ?? '' }))) return
    try {
      await watchlistsApi.remove(id)
      if (activeId === id) setActiveId(null)
      await reload()
    } catch (err) {
      alert(t('watchlist.deleteFailed') + (err instanceof Error ? err.message : String(err)))
    }
  }

  async function handleAddTicker(ticker: string) {
    if (!active) return
    if (active.items.some((it) => it.ticker === ticker)) {
      alert(t('watchlist.alreadyInList'))
      return
    }
    setAdding(true)
    try {
      await watchlistsApi.addTicker(active.id, ticker)
      setTickerQuery('')
      await reload()
    } catch (err) {
      alert(t('watchlist.addFailed') + (err instanceof Error ? err.message : String(err)))
    } finally {
      setAdding(false)
    }
  }

  async function handleRemoveItem(itemId: number) {
    if (!active) return
    try {
      await watchlistsApi.removeItem(active.id, itemId)
      await reload()
    } catch (err) {
      alert(t('watchlist.removeFailed') + (err instanceof Error ? err.message : String(err)))
    }
  }

  async function persistTabOrder(orderedWatchlists: WatchlistT[]) {
    try {
      await watchlistsApi.reorderWatchlists(orderedWatchlists.map((w) => w.id))
      await reload()
    } catch {
      await reload()
    }
  }

  function handleTabDrop(targetId: number) {
    if (dragTabId === null || dragTabId === targetId) {
      setDragTabId(null)
      return
    }
    const sorted = [...watchlists].sort((a, b) => a.position - b.position)
    const fromIdx = sorted.findIndex((w) => w.id === dragTabId)
    const toIdx = sorted.findIndex((w) => w.id === targetId)
    if (fromIdx < 0 || toIdx < 0) { setDragTabId(null); return }
    const [moved] = sorted.splice(fromIdx, 1)
    sorted.splice(toIdx, 0, moved)
    setDragTabId(null)
    void persistTabOrder(sorted)
  }

  async function persistOrder(items: WatchlistItem[]) {
    if (!active) return
    try {
      await watchlistsApi.reorderItems(active.id, items.map((it) => it.id))
      await reload()
    } catch (err) {
      alert(t('watchlist.reorderFailed') + (err instanceof Error ? err.message : String(err)))
      await reload()
    }
  }

  function moveItem(itemId: number, delta: -1 | 1) {
    if (!active) return
    const items = [...active.items].sort((a, b) => a.sort_order - b.sort_order)
    const idx = items.findIndex((it) => it.id === itemId)
    const newIdx = idx + delta
    if (idx < 0 || newIdx < 0 || newIdx >= items.length) return
    ;[items[idx], items[newIdx]] = [items[newIdx], items[idx]]
    void persistOrder(items)
  }

  function handleDrop(targetItemId: number) {
    if (!active || dragId === null || dragId === targetItemId) {
      setDragId(null)
      return
    }
    const items = [...active.items].sort((a, b) => a.sort_order - b.sort_order)
    const fromIdx = items.findIndex((it) => it.id === dragId)
    const toIdx = items.findIndex((it) => it.id === targetItemId)
    if (fromIdx < 0 || toIdx < 0) {
      setDragId(null)
      return
    }
    const [moved] = items.splice(fromIdx, 1)
    items.splice(toIdx, 0, moved)
    setDragId(null)
    void persistOrder(items)
  }

  const sortedTickers = useMemo(() => {
    const q = tickerQuery.trim().toLowerCase()
    if (!q) return [] as Quote[]
    return tickers
      .filter(
        (t) =>
          t.ticker.toLowerCase().includes(q) ||
          t.name.toLowerCase().includes(q),
      )
      .filter((t) => !active?.items.some((it) => it.ticker === t.ticker))
      .slice(0, 8)
  }, [tickers, tickerQuery, active])

  const orderedItems = useMemo(() => {
    if (!active) return [] as WatchlistItem[]
    return [...active.items].sort((a, b) => a.sort_order - b.sort_order)
  }, [active])

  const reachedFreeLimit = !isPremium && watchlists.length >= 1

  return (
    <>
      <div className="crumb">
        <span className="left">{t('watchlist.crumbLeft')}</span>
        <span>{isPremium ? t('common.premium') : t('common.free')}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">{t('watchlist.kicker')}</div>
          <h1>
            {t('watchlist.titlePre')} <em>{t('watchlist.titleEm')}</em>
          </h1>
          <p className="lede">
            {t('watchlist.lede')}
            {!isPremium && t('watchlist.ledeFreeLimit')}
          </p>
        </div>
        <div className="meta">
          {watchlists.length}
          <strong>{t('watchlist.metaLabel')}</strong>
        </div>
      </div>

      {watchlistsFetch.status === 'loading' && (
        <div className="section-block">
          <div className="empty" aria-busy="true">
            <p>{t('watchlist.loading')}</p>
          </div>
        </div>
      )}

      {watchlistsFetch.status === 'error' && (
        <div className="section-block">
          <div className="empty">
            <h3>{t('watchlist.errorTitle')}</h3>
            <p>
              {watchlistsFetch.error}{' '}
              <button type="button" className="auth-link" onClick={watchlistsFetch.reload}>
                {t('common.retry')}
              </button>
            </p>
          </div>
        </div>
      )}

      <AlertQuickModal
        open={alertModal !== null}
        ticker={alertModal?.ticker ?? ''}
        currentPrice={alertModal?.currentPrice ?? null}
        existingAlert={alertModal?.existingAlert ?? null}
        onClose={() => setAlertModal(null)}
        onSaved={() => alertsFetch.reload()}
      />

      {watchlistsFetch.status === 'success' && (
        <div className="watchlist-layout">
          {/* ── Left: list of watchlists ── */}
          <div className="section-block watchlist-sidebar">
            <div className="section-bar">
              <div>
                <span className="kicker">{t('watchlist.yourLists')}</span>
                <h2>
                  <em>Watchlists</em>
                </h2>
              </div>
            </div>

            {watchlists.length === 0 && (
              <div className="watchlist-empty">
                <p className="watchlist-empty__title">{t('watchlist.noListsTitle')}</p>
                <p className="watchlist-empty__hint">
                  {t('watchlist.noListsHint')}
                </p>
              </div>
            )}

            <ul className="watchlist-tabs" role="tablist">
              {watchlists.map((w) => {
                const isActive = active?.id === w.id
                const isRenaming = renamingId === w.id
                return (
                  <li
                    key={w.id}
                    className={[
                      isActive ? 'is-active' : '',
                      dragTabId === w.id ? 'is-dragging' : '',
                    ].filter(Boolean).join(' ') || undefined}
                    draggable={!isRenaming && watchlists.length > 1}
                    onDragStart={() => setDragTabId(w.id)}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={() => handleTabDrop(w.id)}
                    onDragEnd={() => setDragTabId(null)}
                  >
                    {isRenaming ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault()
                          void handleRename(w.id)
                        }}
                        className="watchlist-rename"
                      >
                        <input
                          type="text"
                          value={renameValue}
                          onChange={(e) => setRenameValue(e.target.value)}
                          autoFocus
                          maxLength={100}
                          aria-label={t('watchlist.renameAria')}
                        />
                        <button type="submit" className="btn btn--ghost btn--sm">
                          {t('watchlist.save')}
                        </button>
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          onClick={() => setRenamingId(null)}
                        >
                          {t('watchlist.cancel')}
                        </button>
                      </form>
                    ) : (
                      <>
                        <button
                          type="button"
                          role="tab"
                          aria-selected={isActive}
                          onClick={() => setActiveId(w.id)}
                          className="watchlist-tab-btn"
                        >
                          <span className="watchlist-tab-name">{w.name}</span>
                          <span className="watchlist-tab-count">{w.items.length}</span>
                        </button>
                        <div className="watchlist-tab-actions">
                          <button
                            type="button"
                            className="auth-link"
                            onClick={() => {
                              setRenamingId(w.id)
                              setRenameValue(w.name)
                            }}
                            aria-label={`${t('watchlist.renamePrefix')} ${w.name}`}
                          >
                            {t('watchlist.rename')}
                          </button>
                          <button
                            type="button"
                            className="auth-link"
                            onClick={() => void handleDelete(w.id)}
                            aria-label={`${t('watchlist.deletePrefix')} ${w.name}`}
                          >
                            {t('common.delete')}
                          </button>
                        </div>
                      </>
                    )}
                  </li>
                )
              })}
            </ul>

            <form className="watchlist-create" onSubmit={handleCreate}>
              <label className="sr-only" htmlFor="wl-new-name">
                {t('watchlist.newListLabel')}
              </label>
              <input
                id="wl-new-name"
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder={t('watchlist.newListPlaceholder')}
                maxLength={100}
                disabled={reachedFreeLimit}
              />
              <button
                type="submit"
                className="btn btn--emerald btn--sm"
                disabled={creating || reachedFreeLimit || !newName.trim()}
              >
                {creating ? t('watchlist.creating') : t('watchlist.create')}
              </button>
            </form>
            {reachedFreeLimit && (
              <p className="tier-hint">
                {t('watchlist.freeTierLimit')}{' '}
                <Link to="/settings?tab=subscription">{t('watchlist.upgradePremium')}</Link> {t('watchlist.forUnlimited')}
              </p>
            )}
          </div>

          {/* ── Right: active watchlist content ── */}
          <div className="section-block watchlist-content">
            {!active && (
              <div className="empty">
                <h3>{t('watchlist.selectOrCreate')}</h3>
                <p>
                  {t('watchlist.selectOrCreateBody')}
                </p>
              </div>
            )}

            {active && (
              <>
                <div className="section-bar">
                  <div>
                    <span className="kicker">{t('watchlist.listContent')}</span>
                    <h2>{active.name}</h2>
                  </div>
                  <div className="right">
                    <span>{t('watchlist.tickerCount', { count: active.items.length })}</span>
                  </div>
                </div>

                {/* Add-ticker typeahead */}
                <div className="watchlist-add-row">
                  <label className="sr-only" htmlFor="wl-add-ticker">
                    {t('watchlist.addTickerAria')}
                  </label>
                  <input
                    id="wl-add-ticker"
                    type="search"
                    value={tickerQuery}
                    onChange={(e) => setTickerQuery(e.target.value)}
                    placeholder={t('watchlist.addTickerPlaceholder')}
                    autoComplete="off"
                    disabled={adding || tickersFetch.status !== 'success'}
                  />
                  {tickersFetch.status !== 'success' && (
                    <span className="tier-hint">{t('watchlist.loadingBvb')}</span>
                  )}
                </div>
                {sortedTickers.length > 0 && (
                  <ul className="watchlist-suggest">
                    {sortedTickers.map((t) => (
                      <li key={t.ticker}>
                        <button
                          type="button"
                          onClick={() => void handleAddTicker(t.ticker)}
                          disabled={adding}
                        >
                          <span className="ticker">{t.ticker}</span>
                          <span className="watchlist-suggest-name">{t.name}</span>
                          <span className={`num ${t.change_pct >= 0 ? 'gain' : 'loss'}`}>
                            {fmtPercent(t.change_pct)}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}

                {/* Items table */}
                {active.items.length === 0 ? (
                  <div className="empty">
                    <h3>{t('watchlist.emptyTitle')}</h3>
                    <p>{t('watchlist.emptyBody')}</p>
                  </div>
                ) : (
                  <table className="dtable watchlist-table">
                    <thead>
                      <tr>
                        <th aria-label={t('watchlist.headReorder')}></th>
                        <th>{t('common.ticker')}</th>
                        <th>{t('common.company')}</th>
                        <th className="num">{t('common.price')}</th>
                        <th className="num">{t('market.headChange')}</th>
                        <th className="num">{t('common.volume')}</th>
                        <th>{t('watchlist.headAlert')}</th>
                        <th aria-label={t('common.actions')}></th>
                      </tr>
                    </thead>
                    <tbody>
                      {orderedItems.map((it, idx) => {
                        const quote = quoteByTicker.get(it.ticker)
                        const existingAlert = activeAlertByTicker.get(it.ticker) ?? null
                        return (
                          <tr
                            key={it.id}
                            draggable
                            onDragStart={() => setDragId(it.id)}
                            onDragOver={(e) => e.preventDefault()}
                            onDrop={() => handleDrop(it.id)}
                            onDragEnd={() => setDragId(null)}
                            className={dragId === it.id ? 'is-dragging' : undefined}
                          >
                            <td className="watchlist-handle">
                              <span aria-hidden="true">⋮⋮</span>
                              <div className="watchlist-move-btns">
                                <button
                                  type="button"
                                  aria-label={t('watchlist.moveUp')}
                                  disabled={idx === 0}
                                  onClick={() => moveItem(it.id, -1)}
                                >
                                  ▲
                                </button>
                                <button
                                  type="button"
                                  aria-label={t('watchlist.moveDown')}
                                  disabled={idx === orderedItems.length - 1}
                                  onClick={() => moveItem(it.id, 1)}
                                >
                                  ▼
                                </button>
                              </div>
                            </td>
                            <td className="ticker">
                              <Link to={`/market/tickers/${it.ticker}`}>{it.ticker}</Link>
                            </td>
                            <td>{quote?.name ?? '—'}</td>
                            <td className="num">{quote ? fmtPrice(quote.last_price) : '—'}</td>
                            <td className={`num ${quote && quote.change_pct >= 0 ? 'gain' : 'loss'}`}>
                              {quote ? fmtPercent(quote.change_pct) : '—'}
                            </td>
                            <td className="num">{quote ? fmtNumber(quote.volume, 0) : '—'}</td>
                            <td>
                              <button
                                type="button"
                                className={`alert-bell${existingAlert ? ' alert-bell--active' : ''}`}
                                onClick={() =>
                                  setAlertModal({
                                    ticker: it.ticker,
                                    currentPrice: quote?.last_price ?? null,
                                    existingAlert,
                                  })
                                }
                                disabled={!isPremium}
                                title={
                                  isPremium
                                    ? existingAlert
                                      ? `${existingAlert.direction === 'above' ? '↑' : '↓'} ${fmtPrice(existingAlert.threshold)} RON`
                                      : t('watchlist.setAlert')
                                    : t('watchlist.premiumFeature')
                                }
                                aria-label={
                                  existingAlert
                                    ? `${t('watchlist.editAlertPrefix')} ${it.ticker}`
                                    : `${t('watchlist.setAlertPrefix')} ${it.ticker}`
                                }
                              >
                                {existingAlert ? (
                                  <>
                                    <span aria-hidden="true">🔔</span>
                                    <span className="alert-bell__threshold">
                                      {existingAlert.direction === 'above' ? '↑' : '↓'}{' '}
                                      {fmtPrice(existingAlert.threshold)}
                                    </span>
                                  </>
                                ) : (
                                  <span aria-hidden="true">🔔</span>
                                )}
                              </button>
                            </td>
                            <td className="num">
                              <button
                                type="button"
                                className="auth-link"
                                onClick={() => void handleRemoveItem(it.id)}
                                aria-label={t('watchlist.removeFromWatchlist', { ticker: it.ticker })}
                              >
                                {t('watchlist.remove')}
                              </button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </>
  )
}

export default Watchlist
