export interface User {
  id: number
  email: string
  nickname: string
  created_at?: string | null
}

export interface Profile {
  level: string
  summary: string
  facts: string[]
  preferences: string[]
}

export interface Conversation {
  id: number
  title: string
  message_count: number
  summary?: string
  created_at?: string | null
  updated_at?: string | null
}

export interface PlanStep {
  id: number
  title: string
  tool: string
  args?: Record<string, unknown>
  reason?: string
  status?: string
}

export interface StepResult {
  step_id: number
  title: string
  tool: string
  status: 'running' | 'success' | 'failed'
  summary?: string
  error?: string
  hint?: string
  latency_ms?: number
  attempts?: number
  preview?: Record<string, unknown>
  artifact?: { type: string; goal_id?: number; quiz_ids?: number[] } | null
  args?: Record<string, unknown>
}

export interface Citation {
  ref: number
  source: string
  page?: number
  snippet: string
  score?: number
}

export interface AssistantMeta {
  plan?: { thought?: string; steps?: PlanStep[] }
  steps?: StepResult[]
  citations?: Citation[]
  warnings?: string[]
  latency_ms?: number
  replans?: number
}

export interface Message {
  id: number | string
  role: 'user' | 'assistant'
  content: string
  meta?: AssistantMeta
  pending?: boolean
  created_at?: string | null
}

export interface KbDocument {
  id: number
  original_name: string
  mime: string
  size_bytes: number
  status: 'processing' | 'ready' | 'failed'
  error: string
  chunk_count: number
  char_count: number
  created_at?: string | null
}

export interface KbStats {
  documents: number
  ready_documents: number
  chunks: number
  chars: number
  embedding_degraded: boolean
}

export interface QuizItem {
  id: number
  topic: string
  question: string
  options: string[]
  difficulty: string
  knowledge_point?: string | null
  answered: boolean
  user_answer?: string | null
  is_correct?: boolean | null
  answer?: string | null
  explanation?: string | null
  created_at?: string | null
}

export interface AnswerResult {
  is_correct: boolean
  correct_answer: string
  explanation: string
  mastery: number
  next_review_at?: string | null
}

export interface Mistake {
  mistake_id: number
  quiz_item_id: number
  topic: string
  question: string
  options: string[]
  correct_answer: string
  explanation: string
  wrong_count: number
  review_count: number
  next_review_at: string
}

export interface StudyTask {
  id: number
  goal_id: number
  title: string
  detail: string
  est_minutes: number
  status: 'pending' | 'done' | 'skipped'
  task_date: string
}

export interface Goal {
  id: number
  title: string
  description: string
  target_date?: string | null
  daily_minutes: number
  status: string
  progress: number
  done: number
  total: number
}

export interface Dashboard {
  stats: {
    done_today: number
    today_total: number
    total_tasks: number
    done_tasks: number
    completion_rate: number
    average_mastery: number
    due_mistakes: number
    streak_days: number
    accuracy: number | null
    total_attempts: number
  }
  today_tasks: StudyTask[]
  week: { date: string; label: string; is_today: boolean; tasks: StudyTask[] }[]
  goals: Goal[]
  mastery: { id: number; name: string; subject: string; mastery: number; practice_count: number }[]
  recent_activity: {
    id: number
    topic: string
    question: string
    is_correct: boolean
    created_at: string | null
  }[]
}
