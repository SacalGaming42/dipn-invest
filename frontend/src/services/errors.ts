import axios from 'axios'
import i18n from '../i18n'

/**
 * Pulls a human-friendly error message out of an Axios/Pydantic error.
 *
 * Backend convention:
 *   HTTPException(detail={"error": "<code>", "code": <http>})
 *
 * Pydantic v2 validation errors:
 *   {detail: [{loc, msg, type}]}
 *
 * Known backend error codes are mapped to localized messages via the
 * `errors.*` namespace in the i18n locale files; unknown codes fall back
 * to the raw code so the user still sees something actionable.
 */
function friendly(code: string): string {
  const key = `errors.${code}`
  return i18n.exists(key) ? i18n.t(key) : code
}

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    if (err.code === 'ERR_NETWORK') {
      return i18n.t('errors.network')
    }
    const data = err.response?.data as
      | { detail?: string | { error?: string; code?: number } | Array<{ msg: string }> }
      | undefined
    const detail = data?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg
    if (detail && typeof detail === 'object' && 'error' in detail && detail.error) {
      return friendly(String(detail.error))
    }
    return err.message || i18n.t('errors.unexpected')
  }
  if (err instanceof Error) return err.message
  return i18n.t('errors.unexpected')
}
