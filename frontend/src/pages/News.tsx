import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import { useFetch } from '../hooks/useFetch'
import { api } from '../services/api'

type NewsCategory = 'announcement' | 'press_release' | 'general'

interface Article {
  id: number
  title: string
  summary: string | null
  source: string | null
  url: string
  ticker_tag: string | null
  category: NewsCategory
  published_at: string | null
}

interface NewsResponse {
  items: Article[]
  total: number
  page: number
  per_page: number
}

function News() {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'en' ? 'en-GB' : 'ro-RO'

  const DATELINE_FMT = useMemo(
    () =>
      new Intl.DateTimeFormat(locale, {
        weekday: 'long',
        day: 'numeric',
        month: 'long',
        year: 'numeric',
      }),
    [locale],
  )

  const SHORT_DATE_FMT = useMemo(
    () =>
      new Intl.DateTimeFormat(locale, {
        day: 'numeric',
        month: 'short',
      }),
    [locale],
  )

  function timeAgo(iso: string | null, nowMs: number): string {
    if (!iso) return ''
    const diff = nowMs - new Date(iso).getTime()
    const h = Math.floor(diff / 3_600_000)
    if (h < 1) return t('news.agoLessHour')
    if (h < 24) return t('news.agoH', { h })
    return t('news.agoD', { d: Math.floor(h / 24) })
  }

  function formatShortDate(iso: string | null): string {
    if (!iso) return ''
    return SHORT_DATE_FMT.format(new Date(iso))
  }

  const CATEGORY_LABELS: Record<string, string> = {
    announcement: t('news.catAnnouncement'),
    press_release: t('news.catPressRelease'),
    general: t('news.catGeneral'),
  }

  const [tickerFilter, setTickerFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>(undefined)
  const [page, setPage] = useState(1)

  const applied = tickerFilter.trim().toUpperCase() || undefined

  const { data, status, error } = useFetch(
    () =>
      api
        .get<NewsResponse>('/news', { params: { ticker: applied, category: categoryFilter, page, limit: 20 } })
        .then((r) => r.data),
    [applied, categoryFilter, page],
  )

  const articles: Article[] = data?.items ?? []
  const totalPages = data ? Math.ceil(data.total / data.per_page) : 1

  const [now, setNow] = useState(Date.now)
  useEffect(() => { setNow(Date.now()) }, [data])
  const today = useMemo(() => DATELINE_FMT.format(new Date()), [DATELINE_FMT])
  const hero = articles[0]
  const secondary = articles.slice(1, 5)
  const brevi = articles.slice(5)

  function ArticleMeta({ article }: { article: Article }) {
    return (
      <div className="news-card__meta">
        {article.ticker_tag && (
          <Link to={`/market/tickers/${article.ticker_tag}`} className="news-card__tag">
            {article.ticker_tag}
          </Link>
        )}
        {article.source && <span className="news-card__source">{article.source}</span>}
        <span className="news-card__time">{timeAgo(article.published_at, now)}</span>
      </div>
    )
  }

  return (
    <>
      <div className="crumb">
        <span className="left">{t('news.crumbLeft')}</span>
        <span>{t('news.crumbRight')}</span>
      </div>

      <header className="news-masthead">
        <div className="news-masthead__topline">
          <span>{t('news.city')}</span>
          <span aria-hidden="true">·</span>
          <span>{today}</span>
          {data && (
            <>
              <span aria-hidden="true">·</span>
              <span>{t('news.articlesCount', { count: data.total })}</span>
            </>
          )}
        </div>
        <h1 className="news-nameplate">
          {t('news.titlePre')} <em>{t('news.titleEm')}</em>
        </h1>
        <p className="news-nameplate__deck">
          {t('news.deck')}
        </p>
        <div className="news-edition-strip">
          <span className="news-edition-strip__label">{t('news.todaysEdition')}</span>
          <span className="news-edition-strip__rule" aria-hidden="true" />
          <span className="news-edition-strip__chips">
            {([undefined, 'announcement', 'press_release', 'general'] as (string | undefined)[]).map((cat) => (
              <button
                key={cat ?? 'all'}
                className={`news-chip${categoryFilter === cat ? ' news-chip--active' : ''}`}
                onClick={() => { setCategoryFilter(cat); setPage(1) }}
              >
                {cat ? CATEGORY_LABELS[cat] : t('news.catAll')}
              </button>
            ))}
          </span>
          <span className="news-edition-strip__filter">
            <label htmlFor="news-ticker-filter">{t('news.filterTicker')}</label>
            <input
              id="news-ticker-filter"
              type="search"
              placeholder={t('news.tickerPlaceholder')}
              value={tickerFilter}
              onChange={(e) => {
                setTickerFilter(e.target.value)
                setPage(1)
              }}
              maxLength={16}
            />
          </span>
        </div>
      </header>

      {status === 'loading' && (
        <div className="empty" aria-busy="true">
          <p>{t('news.loadingEdition')}</p>
        </div>
      )}

      {status === 'error' && (
        <div className="empty">
          <h3>{t('news.errorTitle')}</h3>
          <p>{error}</p>
        </div>
      )}

      {status === 'success' && articles.length === 0 && (
        <div className="empty">
          <h3>{t('news.noArticles')}{applied ? ` ${t('news.noArticlesFor', { ticker: applied })}` : ''}.</h3>
          <p>{t('news.noArticlesBody')}</p>
        </div>
      )}

      {status === 'success' && hero && (
        <article className="news-hero">
          <div className="news-hero__kicker">
            <span>{t('news.frontPage')}</span>
            <span className="news-hero__hairline" aria-hidden="true" />
            {hero.published_at && <span>{formatShortDate(hero.published_at)}</span>}
          </div>
          <h2 className="news-hero__headline">
            <a href={hero.url} target="_blank" rel="noopener noreferrer">
              {hero.title}
            </a>
          </h2>
          {hero.summary && (
            <p className="news-hero__lede">
              {hero.summary.length > 480 ? `${hero.summary.slice(0, 480)}…` : hero.summary}
            </p>
          )}
          <div className="news-hero__byline">
            {hero.source && <span className="news-card__source">{hero.source}</span>}
            {hero.ticker_tag && (
              <Link
                to={`/market/tickers/${hero.ticker_tag}`}
                className="news-card__tag"
              >
                {hero.ticker_tag}
              </Link>
            )}
            <span className="news-card__time">{timeAgo(hero.published_at, now)}</span>
          </div>
        </article>
      )}

      {status === 'success' && secondary.length > 0 && (
        <section className="news-section">
          <div className="news-section__heading">
            <span className="news-section__kicker">{t('news.editionKicker')}</span>
            <h3>
              {t('news.shortPre')} <em>{t('news.shortEm')}</em>
            </h3>
            <span className="news-section__rule" aria-hidden="true" />
          </div>
          <div className="news-grid">
            {secondary.map((a) => (
              <article key={a.id} className="news-card">
                <ArticleMeta article={a} />
                <a
                  href={a.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="news-card__title"
                >
                  {a.title}
                </a>
                {a.summary && (
                  <p className="news-card__summary">
                    {a.summary.length > 160 ? `${a.summary.slice(0, 160)}…` : a.summary}
                  </p>
                )}
              </article>
            ))}
          </div>
        </section>
      )}

      {status === 'success' && brevi.length > 0 && (
        <section className="news-section">
          <div className="news-section__heading">
            <span className="news-section__kicker">{t('news.breviKicker')}</span>
            <h3>
              {t('news.breviTitlePre')} <em>{t('news.breviTitleEm')}</em>
            </h3>
            <span className="news-section__rule" aria-hidden="true" />
          </div>
          <ul className="news-brevi">
            {brevi.map((a) => (
              <li key={a.id} className="news-brevi__item">
                <a
                  href={a.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="news-brevi__title"
                >
                  {a.title}
                </a>
                <span className="news-brevi__leader" aria-hidden="true" />
                <span className="news-brevi__date">
                  {a.ticker_tag && (
                    <Link
                      to={`/market/tickers/${a.ticker_tag}`}
                      className="news-brevi__tag"
                    >
                      {a.ticker_tag}
                    </Link>
                  )}
                  <span>{formatShortDate(a.published_at) || timeAgo(a.published_at, now)}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {totalPages > 1 && (
        <div className="news-pagination">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            {t('news.prevEdition')}
          </button>
          <span>
            <Trans i18nKey="news.pageOf" values={{ page, total: totalPages }}>
              <em>of</em>
            </Trans>
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
          >
            {t('news.nextEdition')}
          </button>
        </div>
      )}
    </>
  )
}

export default News
