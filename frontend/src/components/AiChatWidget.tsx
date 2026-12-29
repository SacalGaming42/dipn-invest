import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import ReactMarkdown from 'react-markdown'
import { useTranslation } from 'react-i18next'
import { aiApi, type AiChatHistoryMessage } from '../services/ai'
import { extractApiError } from '../services/errors'
import { useFocusTrap } from '../hooks/useFocusTrap'

interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'error'
  text: string
}

const STORAGE_KEY = 'dipn-ai-chat-history'
const MAX_HISTORY = 40 // hard cap so localStorage doesn't bloat
// Number of recent turns to send back as session memory. 10 covers ~5
// back-and-forth exchanges, which is what Gemini handles well without
// stretching the free-tier context budget.
const HISTORY_TURNS = 10

// Quick-prompt labels are translated at render time; the prompt text itself
// stays in Romanian intentionally — the model is instructed to answer in
// whatever language the user writes in, so a Romanian prompt yields a
// Romanian answer regardless of the UI language. EN users get an EN label
// but if they pick "Explain P/E", they still send a Romanian prompt; if
// they type their own EN question, they get an EN answer.
const QUICK_PROMPTS: { labelKey: string; prompt: string }[] = [
  { labelKey: 'ai.quick.myPortfolio', prompt: 'Dă-mi un sumar al portofoliului meu: ce dețin, P&L total și unde stau cel mai bine / cel mai prost azi.' },
  { labelKey: 'ai.quick.explainPE', prompt: 'Explică-mi pe scurt ce e P/E ratio și cum îl folosesc când mă uit la o acțiune de la BVB.' },
  { labelKey: 'ai.quick.todayMarket', prompt: 'Ce face piața din România azi? Care sunt mișcările notabile pe indicele BET și pe tickerele principale?' },
]

function loadHistory(): ChatMessage[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw) as ChatMessage[]
    if (!Array.isArray(parsed)) return []
    return parsed.slice(-MAX_HISTORY)
  } catch {
    return []
  }
}

function saveHistory(messages: ChatMessage[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(messages.slice(-MAX_HISTORY)))
  } catch {
    // localStorage may be full or disabled — silently ignore
  }
}

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

function AiChatWidget() {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState<ChatMessage[]>(() => loadHistory())
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState(false)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  // Trap Tab focus inside the dialog while open; Escape closes it and focus
  // returns to the FAB.
  useFocusTrap(panelRef, open, () => setOpen(false))

  // Put the caret straight into the message box when the panel opens.
  useEffect(() => {
    if (open) textareaRef.current?.focus()
  }, [open])

  useEffect(() => {
    saveHistory(messages)
  }, [messages])

  // Autosize textarea to content (up to ~120px).
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`
  }, [draft])

  // Scroll to bottom when a new message arrives or the panel opens.
  useEffect(() => {
    if (!open) return
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, open, pending])

  async function send(text: string) {
    const trimmed = text.trim()
    if (!trimmed || pending) return

    // Build history from the last N turns, skipping error bubbles.
    const history: AiChatHistoryMessage[] = messages
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .slice(-HISTORY_TURNS)
      .map((m) => ({ role: m.role as 'user' | 'assistant', content: m.text }))

    const userMsg: ChatMessage = { id: makeId(), role: 'user', text: trimmed }
    const assistantId = makeId()
    setMessages((prev) => [...prev, userMsg])
    setDraft('')
    setPending(true)

    // Optimistically add an empty assistant bubble that will fill via streaming.
    setMessages((prev) => [...prev, { id: assistantId, role: 'assistant', text: '' }])

    try {
      await aiApi.chatStream(trimmed, history, (chunk) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantId ? { ...m, text: m.text + chunk } : m,
          ),
        )
      })
    } catch (err) {
      // Remove the empty assistant bubble and show error instead.
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== assistantId),
        { id: makeId(), role: 'error', text: extractApiError(err) },
      ])
    } finally {
      setPending(false)
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void send(draft)
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter inserts newline (chat-app convention).
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void send(draft)
    }
  }

  function clearHistory() {
    setMessages([])
    localStorage.removeItem(STORAGE_KEY)
  }

  return (
    <>
      <button
        type="button"
        className={`ai-fab${open ? ' ai-fab--open' : ''}`}
        onClick={() => setOpen((v) => !v)}
        aria-label={open ? t('common.close') : t('ai.openLabel')}
        aria-expanded={open}
      >
        {open ? (
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <line x1="6" y1="6" x2="18" y2="18" />
            <line x1="6" y1="18" x2="18" y2="6" />
          </svg>
        ) : (
          <>
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
            </svg>
            <span className="ai-fab__label">{t('ai.title')}</span>
          </>
        )}
      </button>

      {open && (
        <div className="ai-chat" ref={panelRef} role="dialog" aria-modal="true" aria-label={t('ai.openLabel')}>
          <header className="ai-chat__header">
            <div>
              <div className="kicker">{t('ai.title')}</div>
              <h3>{t('ai.subtitle')} <em>{t('ai.subtitleAccent')}</em></h3>
            </div>
            <button
              type="button"
              className="ai-chat__clear"
              onClick={clearHistory}
              disabled={messages.length === 0 || pending}
              title={t('ai.clear')}
            >
              {t('ai.clear')}
            </button>
          </header>

          <div
            className="ai-chat__messages"
            ref={scrollRef}
            role="log"
            aria-live="polite"
            aria-busy={pending}
          >
            {messages.length === 0 && (
              <div className="ai-chat__empty">
                <p>{t('ai.empty')}</p>
                <div className="ai-chat__quick">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q.labelKey}
                      type="button"
                      className="ai-chat__quick-btn"
                      onClick={() => void send(q.prompt)}
                      disabled={pending}
                    >
                      {t(q.labelKey)}
                    </button>
                  ))}
                </div>
                <p className="ai-chat__hint">{t('ai.hint')}</p>
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={`ai-msg ai-msg--${m.role}`}>
                {m.role === 'assistant' ? (
                  <div className="ai-msg__bubble">
                    <ReactMarkdown>{m.text}</ReactMarkdown>
                  </div>
                ) : (
                  <div className="ai-msg__bubble">{m.text}</div>
                )}
              </div>
            ))}
            {pending && (
              <div className="ai-msg ai-msg--assistant ai-msg--pending">
                <div className="ai-msg__bubble">
                  <span className="ai-dot" />
                  <span className="ai-dot" />
                  <span className="ai-dot" />
                </div>
              </div>
            )}
          </div>

          <form className="ai-chat__form" onSubmit={onSubmit}>
            <textarea
              ref={textareaRef}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={t('ai.placeholder')}
              rows={1}
              disabled={pending}
              aria-label={t('ai.messageAria')}
            />
            <button
              type="submit"
              className="ai-chat__send"
              disabled={!draft.trim() || pending}
              aria-label={t('ai.sendAria')}
            >
              <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
            </button>
          </form>
        </div>
      )}
    </>
  )
}

export default AiChatWidget
