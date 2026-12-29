import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { adminApi, type AdminUserReport, type AdminUserSummary } from '../services/admin'
import { extractApiError } from '../services/errors'
import { useFetch } from '../hooks/useFetch'
import { useAuthStore } from '../store/auth'

const KYC_BADGE: Record<string, string> = {
  pending: 'badge--neutral',
  submitted: 'badge--warning',
  approved: 'badge--success',
  rejected: 'badge--danger',
}

function AdminUsers() {
  const { t, i18n } = useTranslation()
  const dateLocale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'
  const user = useAuthStore((s) => s.user)
  const [page, setPage] = useState(1)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [report, setReport] = useState<AdminUserReport | null>(null)
  const [reportLoading, setReportLoading] = useState(false)
  const [reportError, setReportError] = useState<string | null>(null)

  const { data: users, status, error } = useFetch(
    () => adminApi.listUsers(page, 25),
    [page],
  )
  const loading = status === 'loading' || status === 'idle'

  if (!user || (user.role !== 'admin' && user.role !== 'qa')) {
    return (
      <div className="page-shell">
        <p className="text-danger">{t('admin.forbidden')}</p>
      </div>
    )
  }

  async function openReport(u: AdminUserSummary) {
    setSelectedId(u.id)
    setReport(null)
    setReportError(null)
    setReportLoading(true)
    try {
      const r = await adminApi.getUserReport(u.id)
      setReport(r)
    } catch (err) {
      setReportError(extractApiError(err))
    } finally {
      setReportLoading(false)
    }
  }

  function closeReport() {
    setSelectedId(null)
    setReport(null)
    setReportError(null)
  }

  function fmtDate(iso: string) {
    return new Date(iso).toLocaleDateString(dateLocale, { day: '2-digit', month: 'short', year: 'numeric' })
  }

  return (
    <div className="page-shell">
      <header className="page-header">
        <span className="kicker">{t('admin.kicker')}</span>
        <h1>{t('admin.title')}</h1>
        <p className="subtitle">{t('admin.subtitle')}</p>
      </header>

      {loading && <p className="loading-text">{t('common.loading')}</p>}
      {error && <p className="text-danger">{error}</p>}

      {users && (
        <>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>{t('admin.col.email')}</th>
                  <th>{t('admin.col.name')}</th>
                  <th>{t('admin.col.role')}</th>
                  <th>{t('admin.col.kyc')}</th>
                  <th>{t('admin.col.tier')}</th>
                  <th>{t('admin.col.verified')}</th>
                  <th>{t('admin.col.active')}</th>
                  <th>{t('admin.col.created')}</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id} className={selectedId === u.id ? 'is-selected' : undefined}>
                    <td className="admin-table__id">#{u.id}</td>
                    <td>{u.email}</td>
                    <td>{u.full_name ?? '—'}</td>
                    <td>
                      <span className={`badge ${u.role === 'admin' ? 'badge--accent' : u.role === 'qa' ? 'badge--warning' : 'badge--neutral'}`}>
                        {u.role}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${KYC_BADGE[u.kyc_status] ?? 'badge--neutral'}`}>
                        {u.kyc_status}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${u.subscription_tier === 'premium' ? 'badge--accent' : 'badge--neutral'}`}>
                        {u.subscription_tier}
                      </span>
                    </td>
                    <td>{u.email_verified ? '✓' : '✗'}</td>
                    <td>{u.is_active ? '✓' : '✗'}</td>
                    <td className="admin-table__date">{fmtDate(u.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => openReport(u)}
                      >
                        {t('admin.viewReport')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="admin-pagination">
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              ←
            </button>
            <span>{t('admin.page', { page })}</span>
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              disabled={users.length < 25}
              onClick={() => setPage((p) => p + 1)}
            >
              →
            </button>
          </div>
        </>
      )}

      {selectedId !== null && (
        <div className="admin-report-backdrop" onClick={closeReport} role="presentation">
          <div
            className="admin-report"
            role="dialog"
            aria-modal="true"
            aria-label={t('admin.reportTitle')}
            onClick={(e) => e.stopPropagation()}
          >
            <header className="admin-report__header">
              <h2>{t('admin.reportTitle')}</h2>
              <button
                type="button"
                className="alert-modal__close"
                aria-label={t('common.close')}
                onClick={closeReport}
              >
                ×
              </button>
            </header>

            {reportLoading && <p className="loading-text">{t('common.loading')}</p>}
            {reportError && <p className="text-danger">{reportError}</p>}

            {report && (
              <div className="admin-report__body">
                <section className="admin-report__section">
                  <h3>{t('admin.report.profile')}</h3>
                  <dl className="admin-report__dl">
                    <dt>{t('admin.col.email')}</dt><dd>{report.user.email}</dd>
                    <dt>{t('admin.col.name')}</dt><dd>{report.user.full_name ?? '—'}</dd>
                    <dt>{t('admin.col.role')}</dt><dd>{report.user.role}</dd>
                    <dt>{t('admin.col.kyc')}</dt><dd>{report.user.kyc_status}</dd>
                    <dt>{t('admin.col.tier')}</dt><dd>{report.user.subscription_tier}</dd>
                    <dt>{t('admin.col.accountType')}</dt><dd>{report.user.account_type}</dd>
                    <dt>{t('admin.col.verified')}</dt><dd>{report.user.email_verified ? t('common.yes') : t('common.no')}</dd>
                    <dt>{t('admin.col.active')}</dt><dd>{report.user.is_active ? t('common.yes') : t('common.no')}</dd>
                    <dt>{t('admin.col.created')}</dt><dd>{fmtDate(report.user.created_at)}</dd>
                    <dt>{t('admin.report.activeSessions')}</dt><dd>{report.active_sessions}</dd>
                  </dl>
                </section>

                {report.subscription && (
                  <section className="admin-report__section">
                    <h3>{t('admin.report.subscription')}</h3>
                    <dl className="admin-report__dl">
                      <dt>{t('admin.col.tier')}</dt><dd>{report.subscription.tier}</dd>
                      <dt>{t('admin.report.billingCycle')}</dt><dd>{report.subscription.billing_cycle}</dd>
                      <dt>{t('admin.report.subStatus')}</dt><dd>{report.subscription.status}</dd>
                      <dt>{t('admin.report.nextBilling')}</dt>
                      <dd>{report.subscription.next_billing_date ? fmtDate(report.subscription.next_billing_date) : '—'}</dd>
                    </dl>
                  </section>
                )}

                <section className="admin-report__section">
                  <h3>{t('admin.report.orders', { total: report.total_orders })}</h3>
                  {report.recent_orders.length === 0 ? (
                    <p className="admin-report__empty">{t('admin.report.noOrders')}</p>
                  ) : (
                    <table className="admin-table admin-table--sm">
                      <thead>
                        <tr>
                          <th>ID</th>
                          <th>Ticker</th>
                          <th>{t('admin.col.type')}</th>
                          <th>Qty</th>
                          <th>{t('admin.col.status')}</th>
                          <th>Paper</th>
                          <th>{t('admin.col.created')}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {report.recent_orders.map((o) => (
                          <tr key={o.id}>
                            <td>#{o.id}</td>
                            <td><strong>{o.ticker}</strong></td>
                            <td>{o.order_type}</td>
                            <td>{o.quantity}</td>
                            <td>{o.status}</td>
                            <td>{o.is_paper ? '✓' : '—'}</td>
                            <td>{fmtDate(o.created_at)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </section>

                {report.kyc_documents.length > 0 && (
                  <section className="admin-report__section">
                    <h3>{t('admin.report.kycDocs')}</h3>
                    <ul className="admin-report__kyc-list">
                      {report.kyc_documents.map((d) => (
                        <li key={d.id}>
                          <span className="badge badge--neutral">{d.document_type}</span>
                          <span>{d.original_filename}</span>
                          <span className="admin-report__doc-date">{fmtDate(d.submitted_at)}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default AdminUsers
