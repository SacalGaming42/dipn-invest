import { getAccessToken, refreshNow } from './api'

export interface AiChatHistoryMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AiChatRequest {
  message: string
  history?: AiChatHistoryMessage[]
}

export interface AiChatResponse {
  reply: string
}

// --- AI UI-orchestration protocol (EPIC #331 / #332) ------------------------
// Mirror of backend/app/schemas/ai.py. Keep the two in sync when adding an
// action. The assistant can dispatch one of these over the chat SSE stream as
// `data: {"action": "...", "params": {...}}`; the store + overlays that react
// to them land in #334 / #335 / #336.

export type UiAction =
  | { action: 'open_company_report'; params: { ticker: string } }
  | { action: 'open_portfolio_overview'; params: Record<string, never> }
  | { action: 'compare_tickers_fullscreen'; params: { tickers: string[] } }

/**
 * Runtime-validate a raw SSE action payload into a typed UiAction.
 * Returns null for anything malformed or unknown — callers must never throw
 * on a bad action (a stray event should be logged + ignored, not crash chat).
 *
 * Deliberately dependency-free; #334 may replace this with a zod schema if the
 * team adopts zod, but the contract (shapes + normalisation) stays identical.
 */
export function parseUiAction(raw: unknown): UiAction | null {
  if (!raw || typeof raw !== 'object') return null
  const o = raw as Record<string, unknown>
  const p = (o.params ?? {}) as Record<string, unknown>

  switch (o.action) {
    case 'open_company_report': {
      const ticker = typeof p.ticker === 'string' ? p.ticker.trim().toUpperCase() : ''
      return ticker ? { action: 'open_company_report', params: { ticker } } : null
    }
    case 'open_portfolio_overview':
      return { action: 'open_portfolio_overview', params: {} }
    case 'compare_tickers_fullscreen': {
      const list = Array.isArray(p.tickers) ? (p.tickers as unknown[]) : []
      const tickers = list
        .filter((t): t is string => typeof t === 'string')
        .map((t) => t.trim().toUpperCase())
        .filter(Boolean)
      return tickers.length >= 2
        ? { action: 'compare_tickers_fullscreen', params: { tickers } }
        : null
    }
    default:
      return null
  }
}

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1'

export const aiApi = {
  /**
   * Stream chat response via SSE. Calls onChunk for each text chunk,
   * resolves when streaming is done, rejects on network/server error.
   */
  chatStream: async (
    message: string,
    history: AiChatHistoryMessage[],
    onChunk: (chunk: string) => void,
    signal?: AbortSignal,
  ): Promise<void> => {
    const doFetch = (token: string | null) =>
      fetch(`${BASE_URL}/ai/chat/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ message, history }),
        signal,
      })

    let resp = await doFetch(getAccessToken())

    // Raw fetch bypasses the axios 401-refresh interceptor — do the same
    // dance manually: refresh once (shared/deduped) and retry.
    if (resp.status === 401) {
      const newToken = await refreshNow()
      if (newToken) {
        resp = await doFetch(newToken)
      }
    }

    if (!resp.ok) {
      throw new Error(`AI stream error: ${resp.status}`)
    }

    const reader = resp.body!.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() ?? ''

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue
        const raw = line.slice(6)
        if (raw === '[DONE]') return
        let payload: { chunk?: string; error?: string }
        try {
          payload = JSON.parse(raw) as { chunk?: string; error?: string }
        } catch {
          continue // malformed SSE line — ignore
        }
        // Outside the parse try/catch — a server-reported error must reach
        // the caller, not be swallowed as a "malformed line".
        if (payload.error) throw new Error(payload.error)
        if (payload.chunk) onChunk(payload.chunk)
      }
    }
  },
}
