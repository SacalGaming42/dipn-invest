// Mirrors backend/app/api/education.py.

export type ContentType = 'basic' | 'premium' | string

export interface Module {
  id: number
  title: string
  slug: string
  content_type: ContentType
  content_url: string | null
  order_index: number
  has_content?: boolean
}

export interface ModuleContent {
  slug: string
  title: string
  content_markdown: string
}

export interface ProgressRequest {
  quiz_score?: number | null
}

export interface QuizQuestion {
  id: number
  question: string
  options: string[]
}

export interface QuizSubmitResponse {
  score: number
  correct: number
  total: number
  results: boolean[]
  correct_answers: number[]
}
