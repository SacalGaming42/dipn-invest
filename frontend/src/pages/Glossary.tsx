import { useCallback, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { educationApi } from '../services/education'

function GlossaryTerm() {
  const { slug } = useParams<{ slug: string }>()
  const fetch = useFetch(useCallback(() => educationApi.getGlossaryTerm(slug!), [slug]))
  const d = fetch.data

  return (
    <main className="page-content">
      <div className="crumb">
        <span className="left">
          <Link to="/education">Educație</Link> · <Link to="/education/glossary">Glosar</Link>
        </span>
      </div>
      {fetch.status === 'loading' && <p className="loading-hint">Se încarcă…</p>}
      {fetch.status === 'error' && <p className="error-hint">Termenul nu a fost găsit.</p>}
      {fetch.status === 'success' && d && (
        <article className="glossary-term-page">
          <div className="kicker">{d.category}</div>
          <h1>{d.title}</h1>
          <div
            className="glossary-term-body prose"
            dangerouslySetInnerHTML={{ __html: markdownToHtml(d.content_markdown) }}
          />
          <Link to="/education/glossary" className="btn btn--ghost btn--sm glossary-back">
            ← Înapoi la glosar
          </Link>
        </article>
      )}
    </main>
  )
}

function markdownToHtml(md: string): string {
  return md
    .replace(/^## (.+)$/gm, '<h2>$1</h2>')
    .replace(/^### (.+)$/gm, '<h3>$1</h3>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`(.+?)`/g, '<code>$1</code>')
    .replace(/^- (.+)$/gm, '<li>$1</li>')
    .replace(/(<li>.*<\/li>(\n|$))+/g, (m) => `<ul>${m}</ul>`)
    .replace(/\n\n/g, '</p><p>')
    .replace(/^(?!<[hul])(.+)$/gm, '<p>$1</p>')
    .replace(/<p><\/p>/g, '')
}

function GlossaryList() {
  const [query, setQuery] = useState('')
  const fetch = useFetch(useCallback(() => educationApi.listGlossary(), []))
  const terms = fetch.data ?? []

  const filtered = useMemo(() => {
    const q = query.toLowerCase().trim()
    return q ? terms.filter((t) => t.title.toLowerCase().includes(q) || t.slug.includes(q)) : terms
  }, [terms, query])

  const grouped = useMemo(() => {
    const map = new Map<string, typeof terms>()
    for (const t of filtered) {
      const g = map.get(t.category) ?? []
      g.push(t)
      map.set(t.category, g)
    }
    return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b))
  }, [filtered])

  return (
    <main className="page-content">
      <div className="crumb">
        <span className="left"><Link to="/education">Educație</Link> · Glosar</span>
      </div>
      <div className="page-title">
        <div>
          <div className="kicker">Termeni financiari</div>
          <h1>Glosarul <em>investitorului</em></h1>
          <p className="lede">Definiții clare pentru termenii BVB, analiză fundamentală și tranzacționare.</p>
        </div>
        <div className="meta">{terms.length}<strong>Termeni</strong></div>
      </div>

      <div className="glossary-search-wrap">
        <input
          type="search"
          placeholder="Caută un termen…"
          className="glossary-search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      {fetch.status === 'loading' && <p className="loading-hint">Se încarcă…</p>}
      {fetch.status === 'success' && filtered.length === 0 && (
        <p className="glossary-empty">Niciun termen găsit pentru „{query}".</p>
      )}

      {grouped.map(([category, items]) => (
        <div key={category} className="glossary-group">
          <h2 className="glossary-group-title">{category}</h2>
          <div className="glossary-grid">
            {items.map((t) => (
              <Link key={t.slug} to={`/education/glossary/${t.slug}`} className="glossary-card">
                <strong>{t.title}</strong>
              </Link>
            ))}
          </div>
        </div>
      ))}
    </main>
  )
}

export function Glossary() {
  const { slug } = useParams<{ slug?: string }>()
  return slug ? <GlossaryTerm /> : <GlossaryList />
}

export default Glossary
