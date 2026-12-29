import { api } from './api'
import type {
  Module,
  ModuleContent,
  ProgressRequest,
  QuizQuestion,
  QuizSubmitResponse,
} from '../types/education'

export const educationApi = {
  listModules: () =>
    api.get<Module[]>('/education/modules').then((r) => r.data),

  getModule: (slug: string) =>
    api.get<Module>(`/education/modules/${slug}`).then((r) => r.data),

  getContent: (slug: string) =>
    api.get<ModuleContent>(`/education/modules/${slug}/content`).then((r) => r.data),

  markProgress: (slug: string, body: ProgressRequest = {}) =>
    api
      .post<void>(`/education/modules/${slug}/progress`, body)
      .then(() => undefined),

  getQuiz: (slug: string) =>
    api.get<QuizQuestion[]>(`/education/modules/${slug}/quiz`).then((r) => r.data),

  submitQuiz: (slug: string, answers: number[]) =>
    api
      .post<QuizSubmitResponse>(`/education/modules/${slug}/quiz/submit`, { answers })
      .then((r) => r.data),

  listGlossary: () =>
    api.get<{ slug: string; title: string; category: string }[]>('/education/glossary').then((r) => r.data),

  getGlossaryTerm: (slug: string) =>
    api
      .get<{ slug: string; title: string; category: string; content_markdown: string }>(
        `/education/glossary/${slug}`,
      )
      .then((r) => r.data),
}
