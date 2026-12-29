import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import { Link, useParams } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import ReactMarkdown from 'react-markdown'
import { useFetch } from '../hooks/useFetch'
import { educationApi } from '../services/education'
import { extractApiError } from '../services/errors'
import type { QuizQuestion, QuizSubmitResponse } from '../types/education'

type QuizState =
  | { kind: 'loading' }
  | { kind: 'none' }
  | { kind: 'error'; message: string }
  | { kind: 'answering'; questions: QuizQuestion[]; answers: (number | null)[] }
  | { kind: 'submitting'; questions: QuizQuestion[]; answers: number[] }
  | { kind: 'reviewing'; questions: QuizQuestion[]; answers: number[]; result: QuizSubmitResponse }

const PASS_THRESHOLD = 80

function ModuleDetail() {
  const { t } = useTranslation()
  const { slug = '' } = useParams<{ slug: string }>()
  const { data, status, error, reload } = useFetch(
    () => educationApi.getModule(slug),
    [slug],
  )
  const contentFetch = useFetch(
    () => educationApi.getContent(slug),
    [slug],
  )

  const [quizState, setQuizState] = useState<QuizState>({ kind: 'loading' })

  const loadQuiz = useCallback(async () => {
    if (!slug) return
    setQuizState({ kind: 'loading' })
    try {
      const questions = await educationApi.getQuiz(slug)
      setQuizState({
        kind: 'answering',
        questions,
        answers: questions.map(() => null),
      })
    } catch (err) {
      if (axios.isAxiosError(err) && err.response?.status === 404) {
        setQuizState({ kind: 'none' })
        return
      }
      setQuizState({ kind: 'error', message: extractApiError(err) })
    }
  }, [slug])

  useEffect(() => {
    void loadQuiz()
  }, [loadQuiz])

  function selectAnswer(questionIdx: number, optionIdx: number) {
    setQuizState((s) => {
      if (s.kind !== 'answering') return s
      const next = [...s.answers]
      next[questionIdx] = optionIdx
      return { ...s, answers: next }
    })
  }

  async function submitQuiz() {
    if (quizState.kind !== 'answering') return
    if (quizState.answers.some((a) => a === null)) return
    const answers = quizState.answers as number[]
    setQuizState({ kind: 'submitting', questions: quizState.questions, answers })
    try {
      const result = await educationApi.submitQuiz(slug, answers)
      setQuizState({
        kind: 'reviewing',
        questions: quizState.questions,
        answers,
        result,
      })
    } catch (err) {
      setQuizState({ kind: 'error', message: extractApiError(err) })
    }
  }

  function retryQuiz() {
    if (quizState.kind !== 'reviewing') return
    setQuizState({
      kind: 'answering',
      questions: quizState.questions,
      answers: quizState.questions.map(() => null),
    })
  }

  return (
    <>
      <div className="crumb">
        <span className="left">
          <Link to="/education">{t('moduleDetail.crumbLeft')}</Link>
        </span>
        <span>{data?.title ?? slug}</span>
      </div>

      <div className="page-title">
        <div>
          <div className="kicker">
            {data ? (data.content_type === 'basic' ? t('education.basic') : t('education.premium')) : '—'}
          </div>
          <h1>
            {data ? (
              <>
                {t('moduleDetail.modulePre')} <em>{data.title}</em>
              </>
            ) : (
              <em>{t('moduleDetail.loading')}</em>
            )}
          </h1>
          {data?.content_url && (
            <p className="lede">
              <a
                href={data.content_url}
                target="_blank"
                rel="noopener noreferrer"
                className="auth-link"
              >
                {t('moduleDetail.openExternal')}
              </a>
            </p>
          )}
        </div>
        <div className="meta">
          {t('moduleDetail.chapter')}
          <strong>
            {data ? String(data.order_index).padStart(2, '0') : '—'}
          </strong>
        </div>
      </div>

      <div className="section-block">
        {status === 'loading' && (
          <div className="empty" aria-busy="true">
            <p>{t('moduleDetail.loadingModule')}</p>
          </div>
        )}

        {status === 'error' && (
          <div className="empty">
            <h3>{t('moduleDetail.errorTitle')}</h3>
            <p>
              {error}{' '}
              <button type="button" className="auth-link" onClick={reload}>
                {t('common.retry')}
              </button>
            </p>
            {error?.toLowerCase().includes('premium') && (
              <p>
                <Link to="/settings" className="btn btn--emerald btn--sm">
                  {t('moduleDetail.upgradePremium')}
                </Link>
              </p>
            )}
          </div>
        )}

        {status === 'success' && data && (
          <div className="edu-content">
            {contentFetch.status === 'loading' && (
              <p className="edu-lede" aria-busy="true">{t('moduleDetail.loadingLesson')}</p>
            )}

            {contentFetch.status === 'success' && contentFetch.data && (
              <div className="edu-prose">
                <ReactMarkdown>{contentFetch.data.content_markdown}</ReactMarkdown>
              </div>
            )}

            {contentFetch.status === 'error' && (
              <>
                <p className="edu-lede">
                  {t('moduleDetail.noLesson')}
                </p>
                {data.content_url ? (
                  <p>
                    {t('moduleDetail.openExternalInline')}{' '}
                    <a
                      href={data.content_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="auth-link"
                    >
                      {t('moduleDetail.externalResource')}
                    </a>
                    .
                  </p>
                ) : (
                  <p>{t('moduleDetail.tryAgainSoon')}</p>
                )}
              </>
            )}

            <hr className="rule" />

            <Quiz
              slug={slug}
              state={quizState}
              onSelect={selectAnswer}
              onSubmit={submitQuiz}
              onRetry={retryQuiz}
              onReload={loadQuiz}
            />
          </div>
        )}
      </div>
    </>
  )
}

interface QuizProps {
  slug: string
  state: QuizState
  onSelect: (q: number, o: number) => void
  onSubmit: () => void
  onRetry: () => void
  onReload: () => void
}

function Quiz({ slug, state, onSelect, onSubmit, onRetry, onReload }: QuizProps) {
  const { t } = useTranslation()
  if (state.kind === 'loading') {
    return (
      <div className="edu-quiz edu-quiz--loading" aria-busy="true">
        <p className="edu-lede">{t('moduleDetail.loadingQuiz')}</p>
      </div>
    )
  }

  if (state.kind === 'none') {
    return (
      <div className="edu-quiz edu-quiz--none">
        <p className="edu-lede">
          {t('moduleDetail.noQuiz')}
        </p>
        <Link to="/education" className="btn btn--primary btn--sm">
          {t('moduleDetail.backToToc')}
        </Link>
      </div>
    )
  }

  if (state.kind === 'error') {
    return (
      <div className="edu-quiz edu-quiz--error">
        <h3>{t('moduleDetail.quizUnavailable')}</h3>
        <p>
          {state.message}{' '}
          <button type="button" className="auth-link" onClick={onReload}>
            {t('common.retry')}
          </button>
        </p>
      </div>
    )
  }

  const isReviewing = state.kind === 'reviewing'
  const isSubmitting = state.kind === 'submitting'
  const allAnswered =
    state.kind === 'answering' && state.answers.every((a) => a !== null)

  return (
    <div className="edu-quiz">
      <div className="edu-quiz-head">
        <span className="kicker">{t('moduleDetail.verification')}</span>
        <h2>
          <Trans i18nKey="moduleDetail.quizQuestions" values={{ count: state.questions.length }}>
            <em>questions</em>
          </Trans>
        </h2>
      </div>

      {isReviewing && (
        <QuizScoreBanner result={state.result} onRetry={onRetry} slug={slug} />
      )}

      <ol className="edu-quiz-list">
        {state.questions.map((q, qIdx) => {
          const userAnswer = state.answers[qIdx]
          const correctAnswer = isReviewing ? state.result.correct_answers[qIdx] : null
          const wasRight = isReviewing && state.result.results[qIdx]

          return (
            <li key={q.id} className="edu-quiz-q">
              <div className="edu-quiz-q__head">
                <span className="edu-quiz-q__num">{qIdx + 1}</span>
                <span className="edu-quiz-q__text">{q.question}</span>
                {isReviewing && (
                  <span
                    className={`edu-quiz-q__mark ${wasRight ? 'gain' : 'loss'}`}
                    aria-label={wasRight ? t('moduleDetail.markCorrect') : t('moduleDetail.markWrong')}
                  >
                    {wasRight ? '✓' : '✗'}
                  </span>
                )}
              </div>
              <ul className="edu-quiz-options">
                {q.options.map((opt, oIdx) => {
                  const checked = userAnswer === oIdx
                  const isCorrect = isReviewing && correctAnswer === oIdx
                  const wrongChoice = isReviewing && checked && !wasRight
                  let cls = 'edu-quiz-option'
                  if (checked) cls += ' is-checked'
                  if (isReviewing) {
                    if (isCorrect) cls += ' is-correct'
                    if (wrongChoice) cls += ' is-wrong'
                  }
                  return (
                    <li key={oIdx}>
                      <label className={cls}>
                        <input
                          type="radio"
                          name={`q-${q.id}`}
                          checked={checked}
                          disabled={isReviewing || isSubmitting}
                          onChange={() => onSelect(qIdx, oIdx)}
                        />
                        <span className="edu-quiz-option__bullet">
                          {String.fromCharCode(65 + oIdx)}
                        </span>
                        <span className="edu-quiz-option__text">{opt}</span>
                        {isReviewing && isCorrect && (
                          <span className="edu-quiz-option__badge gain">{t('moduleDetail.markCorrect')}</span>
                        )}
                        {wrongChoice && (
                          <span className="edu-quiz-option__badge loss">{t('moduleDetail.yourChoice')}</span>
                        )}
                      </label>
                    </li>
                  )
                })}
              </ul>
            </li>
          )
        })}
      </ol>

      {!isReviewing && (
        <div className="edu-quiz-actions">
          <button
            type="button"
            className="btn btn--emerald"
            onClick={onSubmit}
            disabled={!allAnswered || isSubmitting}
          >
            {isSubmitting ? t('moduleDetail.submitting') : t('moduleDetail.checkAnswers')}
          </button>
          {!allAnswered && (
            <span className="edu-quiz-hint">
              {t('moduleDetail.answerAll', { count: state.questions.length })}
            </span>
          )}
        </div>
      )}
    </div>
  )
}

function QuizScoreBanner({
  result,
  onRetry,
  slug,
}: {
  result: QuizSubmitResponse
  onRetry: () => void
  slug: string
}) {
  const { t } = useTranslation()
  const passed = result.score >= PASS_THRESHOLD
  return (
    <div className={`edu-quiz-banner ${passed ? 'edu-quiz-banner--pass' : 'edu-quiz-banner--fail'}`}>
      <div className="edu-quiz-banner__score">
        <span className="kicker">{t('moduleDetail.score')}</span>
        <strong>{result.score}%</strong>
        <span className="edu-quiz-banner__count">
          {t('moduleDetail.correctOfTotal', { correct: result.correct, total: result.total })}
        </span>
      </div>
      <div className="edu-quiz-banner__msg">
        {passed ? (
          <>
            <span className="edu-quiz-badge" aria-label={t('moduleDetail.badgeAria')}>🏅</span>
            <div>
              <strong>{t('moduleDetail.masteryConfirmed')}</strong>
              <p>{t('moduleDetail.masteryBody', { threshold: PASS_THRESHOLD })}</p>
            </div>
          </>
        ) : (
          <>
            <span className="edu-quiz-badge edu-quiz-badge--retry" aria-hidden="true">↻</span>
            <div>
              <strong>{t('moduleDetail.almostThere')}</strong>
              <p>
                {t('moduleDetail.almostBody', { threshold: PASS_THRESHOLD })}
              </p>
            </div>
          </>
        )}
      </div>
      <div className="edu-quiz-banner__actions">
        <button type="button" className="btn btn--ghost btn--sm" onClick={onRetry}>
          {t('moduleDetail.retakeQuiz')}
        </button>
        <Link to={`/education#${slug}`} className="btn btn--primary btn--sm">
          {t('moduleDetail.backToToc')}
        </Link>
      </div>
    </div>
  )
}

export default ModuleDetail
