import http from './client'
import type {
  AnswerResult,
  Conversation,
  Dashboard,
  Goal,
  KbDocument,
  KbStats,
  Message,
  Mistake,
  Profile,
  QuizItem,
  StudyTask,
  User,
} from '@/types'

export interface MeResponse {
  user: User
  profile: Profile
}

export const authApi = {
  register: (payload: { email: string; password: string; nickname?: string }) =>
    http.post<{ access_token: string; user: User }>('/auth/register', payload).then((r) => r.data),
  login: (payload: { email: string; password: string }) =>
    http.post<{ access_token: string; user: User }>('/auth/login', payload).then((r) => r.data),
  me: () => http.get<MeResponse>('/auth/me').then((r) => r.data),
  updateMe: (payload: { nickname?: string; level?: string; preferences?: Record<string, unknown> }) =>
    http.patch<MeResponse>('/auth/me', payload).then((r) => r.data),
}

export const convApi = {
  list: () => http.get<Conversation[]>('/conversations').then((r) => r.data),
  create: (title = '新的对话') =>
    http.post<Conversation>('/conversations', { title }).then((r) => r.data),
  detail: (id: number) =>
    http
      .get<{ conversation: Conversation; messages: Message[] }>(`/conversations/${id}`)
      .then((r) => r.data),
  rename: (id: number, title: string) =>
    http.patch<Conversation>(`/conversations/${id}`, { title }).then((r) => r.data),
  remove: (id: number) => http.delete(`/conversations/${id}`).then(() => undefined),
}

export const kbApi = {
  list: () => http.get<KbDocument[]>('/kb/documents').then((r) => r.data),
  stats: () => http.get<KbStats>('/kb/stats').then((r) => r.data),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return http
      .post<KbDocument>('/kb/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 300000,
      })
      .then((r) => r.data)
  },
  remove: (id: number) => http.delete(`/kb/documents/${id}`).then(() => undefined),
}

export const quizApi = {
  items: (limit = 40, topic?: string) =>
    http
      .get<QuizItem[]>('/quiz/items', { params: { limit, topic: topic || undefined } })
      .then((r) => r.data),
  answer: (id: number, answer: string) =>
    http.post<AnswerResult>(`/quiz/items/${id}/answer`, { answer }).then((r) => r.data),
  due: () => http.get<Mistake[]>('/quiz/review/due').then((r) => r.data),
  stats: () =>
    http
      .get<{ total_items: number; total_attempts: number; accuracy: number | null; due_reviews: number }>(
        '/quiz/stats',
      )
      .then((r) => r.data),
}

export const studyApi = {
  dashboard: () => http.get<Dashboard>('/study/dashboard').then((r) => r.data),
  goals: () => http.get<Goal[]>('/study/goals').then((r) => r.data),
  goalDetail: (id: number) =>
    http
      .get<{
        id: number
        title: string
        description: string
        target_date: string | null
        daily_minutes: number
        status: string
        weeks: { week: number; title: string; focus: string; tasks: StudyTask[] }[]
      }>(`/study/goals/${id}`)
      .then((r) => r.data),
  tasks: (days = 7) => http.get<StudyTask[]>('/study/tasks', { params: { days } }).then((r) => r.data),
  updateTask: (id: number, status: 'pending' | 'done' | 'skipped') =>
    http.patch<StudyTask>(`/study/tasks/${id}`, { status }).then((r) => r.data),
}
