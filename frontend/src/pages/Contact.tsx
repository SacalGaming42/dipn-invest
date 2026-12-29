import { useState } from 'react'
import { api } from '../services/api'

const SUBJECTS = [
  'Problemă tehnică',
  'Întrebare despre cont',
  'Întrebare despre abonament',
  'Raportare bug',
  'Sugestie',
  'Altele',
]

function Contact() {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [subject, setSubject] = useState(SUBJECTS[0])
  const [message, setMessage] = useState('')
  const [sending, setSending] = useState(false)
  const [sent, setSent] = useState(false)
  const [err, setErr] = useState('')

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (message.trim().length < 10) { setErr('Mesajul trebuie să aibă cel puțin 10 caractere.'); return }
    setSending(true)
    setErr('')
    try {
      await api.post('/support/ticket', { name, email, subject, message })
      setSent(true)
    } catch {
      setErr('Eroare la trimitere. Încearcă din nou sau ne scrie direct la suport@dipninvest.ro.')
    } finally {
      setSending(false)
    }
  }

  return (
    <main className="contact-page">
      <div className="contact-grid">
        {/* Info column */}
        <div className="contact-info">
          <div className="kicker">Suntem aici</div>
          <h1>Contact <em>&amp;</em> Suport</h1>
          <p className="contact-lead">
            Ai o întrebare, un bug de raportat sau o sugestie? Scrie-ne — răspundem în 24h.
          </p>

          <ul className="contact-details">
            <li>
              <svg viewBox="0 0 24 24" width="16" height="16"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z" /><polyline points="22,6 12,13 2,6" /></svg>
              <a href="mailto:suport@dipninvest.ro">suport@dipninvest.ro</a>
            </li>
            <li>
              <svg viewBox="0 0 24 24" width="16" height="16"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07A19.5 19.5 0 0 1 4.69 12a19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 3.62 1h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L7.91 8.6a16 16 0 0 0 6.29 6.29l.96-.96a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z" /></svg>
              <span>+40 700 000 000</span>
            </li>
            <li>
              <svg viewBox="0 0 24 24" width="16" height="16"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z" /><circle cx="12" cy="10" r="3" /></svg>
              <span>București, România</span>
            </li>
          </ul>

          <div className="contact-hours">
            <strong>Program suport</strong>
            <p>Luni – Vineri · 09:00 – 18:00</p>
            <p className="muted">Răspundem în maxim 24h la orice mesaj.</p>
          </div>
        </div>

        {/* Form column */}
        <div className="contact-form-wrap">
          {sent ? (
            <div className="contact-success">
              <svg viewBox="0 0 24 24" width="48" height="48"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" /><polyline points="22 4 12 14.01 9 11.01" /></svg>
              <h2>Mesaj trimis!</h2>
              <p>Am primit solicitarea ta. Îți răspundem în cel mult 24 de ore la adresa <strong>{email}</strong>.</p>
            </div>
          ) : (
            <form className="contact-form" onSubmit={(e) => void handleSubmit(e)}>
              <h2>Trimite-ne un mesaj</h2>

              <div className="field">
                <label htmlFor="ct-name">Nume</label>
                <input
                  id="ct-name"
                  type="text"
                  required
                  minLength={2}
                  maxLength={120}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Numele tău"
                />
              </div>
              <div className="field">
                <label htmlFor="ct-email">Email</label>
                <input
                  id="ct-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="adresa@ta.ro"
                />
              </div>
              <div className="field">
                <label htmlFor="ct-subject">Subiect</label>
                <select
                  id="ct-subject"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                >
                  {SUBJECTS.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              <div className="field">
                <label htmlFor="ct-message">Mesaj</label>
                <textarea
                  id="ct-message"
                  required
                  minLength={10}
                  maxLength={4000}
                  rows={6}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Descrie problema sau întrebarea ta…"
                />
                <span className="field-hint">{message.length} / 4000</span>
              </div>

              {err && <p className="field-error">{err}</p>}

              <button type="submit" className="btn btn--primary" disabled={sending}>
                {sending ? 'Se trimite…' : 'Trimite mesajul'}
              </button>
            </form>
          )}
        </div>
      </div>
    </main>
  )
}

export default Contact
