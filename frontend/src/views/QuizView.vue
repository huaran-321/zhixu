<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  ListChecks,
  RefreshCw,
  Trophy,
  XCircle,
} from 'lucide-vue-next'
import { quizApi } from '@/api'
import { apiError } from '@/api/client'
import { useUiStore } from '@/stores/ui'
import EmptyState from '@/components/ui/EmptyState.vue'
import type { AnswerResult, Mistake, QuizItem } from '@/types'
import { percent } from '@/utils/format'

const router = useRouter()
const ui = useUiStore()

const tab = ref<'practice' | 'review'>('practice')
const items = ref<QuizItem[]>([])
const review = ref<Mistake[]>([])
const stats = ref<{ total_items: number; total_attempts: number; accuracy: number | null; due_reviews: number } | null>(null)
const results = ref<Record<number, AnswerResult>>({})
const chosen = ref<Record<number, string>>({})
const submitting = ref<number | null>(null)
const loading = ref(true)
const topicFilter = ref<string>('全部')

const topics = computed(() => ['全部', ...Array.from(new Set(items.value.map((item) => item.topic).filter(Boolean))).slice(0, 6)])

const filteredItems = computed(() =>
  topicFilter.value === '全部' ? items.value : items.value.filter((item) => item.topic === topicFilter.value),
)

const practiceCount = computed(() => items.value.length)
const reviewCount = computed(() => review.value.length)

function optionLetter(option: string): string {
  return option.trim().charAt(0).toUpperCase()
}

function optionText(option: string): string {
  return option.replace(/^[A-D][.、]\s*/i, '').trim()
}

function isAnswered(id: number): boolean {
  return Boolean(results.value[id])
}

function serverAnswered(item: QuizItem): boolean {
  return item.answered || Boolean(item.user_answer)
}

function correctAnswerOf(item: { id: number; answer?: string | null }): string {
  return (results.value[item.id]?.correct_answer || item.answer || '').toUpperCase()
}

function chosenOf(item: QuizItem): string {
  return (chosen.value[item.id] || item.user_answer || '').toUpperCase()
}

function explanationOf(item: QuizItem): string {
  return results.value[item.id]?.explanation || item.explanation || ''
}

function isCorrect(item: QuizItem): boolean | null {
  if (results.value[item.id]) return results.value[item.id].is_correct
  if (serverAnswered(item)) return Boolean(item.is_correct)
  return null
}

function optionState(item: QuizItem, letter: string): string {
  const answered = isAnswered(item.id) || serverAnswered(item)
  const picked = chosenOf(item)
  if (!answered) return picked === letter ? 'selected' : 'idle'
  const correct = correctAnswerOf(item)
  if (letter === correct) return 'correct'
  if (letter === picked) return 'wrong'
  return 'muted'
}

const optionClasses: Record<string, string> = {
  idle: 'border-ink-200 bg-white text-ink-700 hover:border-brand-300 hover:bg-brand-50/60',
  selected: 'border-brand-400 bg-brand-50 text-brand-800 ring-4 ring-brand-500/10',
  correct: 'border-emerald-300 bg-emerald-50 text-emerald-800',
  wrong: 'border-rose-300 bg-rose-50 text-rose-700',
  muted: 'border-ink-200 bg-white text-ink-400',
}

async function refresh() {
  const [list, due, nextStats] = await Promise.all([quizApi.items(50), quizApi.due(), quizApi.stats()])
  items.value = list
  review.value = due
  stats.value = nextStats
  results.value = {}
  chosen.value = {}
}

onMounted(async () => {
  try {
    await refresh()
  } catch (error) {
    ui.error('加载测验失败', apiError(error))
  } finally {
    loading.value = false
  }
})

async function reload() {
  loading.value = true
  try {
    await refresh()
  } catch (error) {
    ui.error('刷新失败', apiError(error))
  } finally {
    loading.value = false
  }
}

async function choose(quizId: number, letter: string) {
  if (submitting.value !== null) return
  if (results.value[quizId]) return
  const item = items.value.find((entry) => entry.id === quizId)
  if (item && serverAnswered(item)) return

  submitting.value = quizId
  chosen.value[quizId] = letter
  try {
    const result = await quizApi.answer(quizId, letter)
    results.value[quizId] = result
    if (result.is_correct) {
      ui.success('回答正确', `该知识点掌握度更新为 ${percent(result.mastery)}`)
    } else {
      ui.warning('答错了', `正确答案 ${result.correct_answer}，已加入复习队列`)
    }
    stats.value = await quizApi.stats()
    if (tab.value === 'review') {
      review.value = review.value.map((entry) =>
        entry.quiz_item_id === quizId ? { ...entry, review_count: entry.review_count + 1 } : entry,
      )
    }
  } catch (error) {
    delete chosen.value[quizId]
    ui.error('提交失败', apiError(error))
  } finally {
    submitting.value = null
  }
}

function reviewAsItem(entry: Mistake): QuizItem {
  return {
    id: entry.quiz_item_id,
    topic: entry.topic,
    question: entry.question,
    options: entry.options,
    difficulty: 'medium',
    knowledge_point: entry.topic,
    answered: false,
    user_answer: null,
    is_correct: null,
    answer: entry.correct_answer,
    explanation: entry.explanation,
    created_at: null,
  }
}
</script>

<template>
  <div class="h-full overflow-y-auto">
    <div class="mx-auto max-w-4xl px-5 py-6 lg:px-8">
      <header class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 class="text-xl font-semibold tracking-tight text-ink-900">测验与错题</h1>
          <p class="mt-1 text-sm text-ink-500">
            答错的题会按遗忘曲线进入复习队列，连续答对两次即视为掌握。
          </p>
        </div>
        <button class="btn btn-secondary" :disabled="loading" @click="reload">
          <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
          刷新
        </button>
      </header>

      <div class="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div class="card p-4">
          <p class="text-[11px] text-ink-400">题库</p>
          <p class="mt-1 text-lg font-semibold tabular-nums text-ink-900">{{ stats?.total_items ?? 0 }}</p>
        </div>
        <div class="card p-4">
          <p class="text-[11px] text-ink-400">已作答</p>
          <p class="mt-1 text-lg font-semibold tabular-nums text-ink-900">{{ stats?.total_attempts ?? 0 }}</p>
        </div>
        <div class="card p-4">
          <p class="text-[11px] text-ink-400">正确率</p>
          <p class="mt-1 text-lg font-semibold tabular-nums text-ink-900">
            {{ stats?.accuracy === null || stats?.accuracy === undefined ? '—' : percent(stats.accuracy) }}
          </p>
        </div>
        <div class="card p-4">
          <p class="text-[11px] text-ink-400">待复习</p>
          <p class="mt-1 text-lg font-semibold tabular-nums text-amber-600">{{ stats?.due_reviews ?? 0 }}</p>
        </div>
      </div>

      <div class="mt-5 flex items-center gap-1 rounded-xl bg-ink-100/80 p-1">
        <button
          class="flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium transition"
          :class="tab === 'practice' ? 'bg-white text-ink-900 shadow-soft' : 'text-ink-500 hover:text-ink-700'"
          @click="tab = 'practice'"
        >
          <ListChecks class="h-4 w-4" />
          练习
          <span class="chip bg-ink-100 text-ink-500">{{ practiceCount }}</span>
        </button>
        <button
          class="flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium transition"
          :class="tab === 'review' ? 'bg-white text-ink-900 shadow-soft' : 'text-ink-500 hover:text-ink-700'"
          @click="tab = 'review'"
        >
          <AlertCircle class="h-4 w-4" />
          复习队列
          <span class="chip" :class="reviewCount ? 'bg-amber-50 text-amber-600' : 'bg-ink-100 text-ink-500'">
            {{ reviewCount }}
          </span>
        </button>
      </div>

      <!-- 练习 -->
      <section v-if="tab === 'practice'" class="mt-4">
        <div v-if="topics.length > 2" class="mb-3 flex flex-wrap gap-1.5">
          <button
            v-for="topic in topics"
            :key="topic"
            class="chip border transition"
            :class="
              topicFilter === topic
                ? 'border-brand-300 bg-brand-50 text-brand-700'
                : 'border-ink-200 bg-white text-ink-500 hover:border-brand-200'
            "
            @click="topicFilter = topic"
          >
            {{ topic }}
          </button>
        </div>

        <div v-if="loading" class="card px-4 py-12 text-center text-[12px] text-ink-400">加载中…</div>

        <div v-else-if="filteredItems.length" class="space-y-3">
          <article v-for="(item, index) in filteredItems" :key="item.id" class="card p-5">
            <div class="flex flex-wrap items-center gap-2">
              <span class="flex h-6 w-6 items-center justify-center rounded-lg bg-ink-100 text-[11px] font-semibold text-ink-500">
                {{ index + 1 }}
              </span>
              <span class="chip bg-brand-50 text-brand-600">{{ item.topic }}</span>
              <span v-if="item.knowledge_point" class="chip bg-ink-100 text-ink-500">{{ item.knowledge_point }}</span>
              <span
                class="chip"
                :class="{
                  'bg-emerald-50 text-emerald-600': item.difficulty === 'easy',
                  'bg-amber-50 text-amber-600': item.difficulty === 'medium',
                  'bg-rose-50 text-rose-600': item.difficulty === 'hard',
                }"
              >
                {{ item.difficulty === 'easy' ? '基础' : item.difficulty === 'hard' ? '较难' : '中等' }}
              </span>
              <span v-if="isAnswered(item.id) || serverAnswered(item)" class="ml-auto">
                <span v-if="isCorrect(item)" class="chip bg-emerald-50 text-emerald-600">
                  <CheckCircle2 class="h-3 w-3" /> 已答对
                </span>
                <span v-else class="chip bg-rose-50 text-rose-600">
                  <XCircle class="h-3 w-3" /> 曾答错
                </span>
              </span>
            </div>

            <p class="mt-3 whitespace-pre-wrap text-[14px] font-medium leading-6 text-ink-900">{{ item.question }}</p>

            <div class="mt-3 grid gap-2">
              <button
                v-for="option in item.options"
                :key="option"
                class="flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-left text-[13px] leading-5 transition disabled:cursor-default"
                :class="optionClasses[optionState(item, optionLetter(option))]"
                :disabled="isAnswered(item.id) || serverAnswered(item) || submitting === item.id"
                @click="choose(item.id, optionLetter(option))"
              >
                <span class="mt-px flex h-5 w-5 shrink-0 items-center justify-center rounded-md border border-current/20 text-[10px] font-semibold">
                  {{ optionLetter(option) }}
                </span>
                <span>{{ optionText(option) }}</span>
              </button>
            </div>

            <div
              v-if="isAnswered(item.id) || serverAnswered(item)"
              class="mt-3 rounded-xl border px-4 py-3"
              :class="isCorrect(item) ? 'border-emerald-200 bg-emerald-50/60' : 'border-rose-200 bg-rose-50/60'"
            >
              <div class="flex items-center gap-2 text-[12px] font-semibold" :class="isCorrect(item) ? 'text-emerald-700' : 'text-rose-700'">
                <CheckCircle2 v-if="isCorrect(item)" class="h-4 w-4" />
                <XCircle v-else class="h-4 w-4" />
                {{ isCorrect(item) ? '回答正确' : `正确答案是 ${correctAnswerOf(item)}` }}
                <span v-if="results[item.id]" class="ml-auto font-normal text-ink-500">
                  掌握度 {{ percent(results[item.id].mastery) }}
                </span>
              </div>
              <p v-if="explanationOf(item)" class="mt-1.5 whitespace-pre-wrap text-[12px] leading-6 text-ink-600">
                {{ explanationOf(item) }}
              </p>
              <p v-if="results[item.id]?.next_review_at" class="mt-1 text-[11px] text-ink-400">
                下次复习：{{ results[item.id].next_review_at }}
              </p>
            </div>
          </article>
        </div>

        <EmptyState
          v-else
          title="题库还是空的"
          description="回到对话，让知序根据你的资料出几道题。例如：「根据我的笔记出 5 道线性代数题」。"
        >
          <template #icon><ListChecks class="h-6 w-6" /></template>
          <template #action>
            <button class="btn btn-primary" @click="router.push('/chat')">
              去对话出题
              <ChevronRight class="h-4 w-4" />
            </button>
          </template>
        </EmptyState>
      </section>

      <!-- 复习 -->
      <section v-else class="mt-4">
        <div v-if="loading" class="card px-4 py-12 text-center text-[12px] text-ink-400">加载中…</div>

        <div v-else-if="review.length" class="space-y-3">
          <p class="mb-1 flex items-center gap-1.5 text-[11px] text-ink-400">
            <AlertCircle class="h-3.5 w-3.5 text-amber-500" />
            按遗忘曲线安排，错得越多越靠前
          </p>
          <article v-for="entry in review" :key="entry.mistake_id" class="card p-5">
            <div class="flex flex-wrap items-center gap-2">
              <span class="chip bg-amber-50 text-amber-700">错 {{ entry.wrong_count }} 次</span>
              <span class="chip bg-brand-50 text-brand-600">{{ entry.topic }}</span>
              <span class="ml-auto text-[11px] text-ink-400">计划复习 {{ entry.next_review_at }}</span>
            </div>

            <p class="mt-3 whitespace-pre-wrap text-[14px] font-medium leading-6 text-ink-900">{{ entry.question }}</p>

            <div class="mt-3 grid gap-2">
              <button
                v-for="option in entry.options"
                :key="option"
                class="flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-left text-[13px] leading-5 transition disabled:cursor-default"
                :class="optionClasses[optionState(reviewAsItem(entry), optionLetter(option))]"
                :disabled="isAnswered(entry.quiz_item_id) || submitting === entry.quiz_item_id"
                @click="choose(entry.quiz_item_id, optionLetter(option))"
              >
                <span class="mt-px flex h-5 w-5 shrink-0 items-center justify-center rounded-md border border-current/20 text-[10px] font-semibold">
                  {{ optionLetter(option) }}
                </span>
                <span>{{ optionText(option) }}</span>
              </button>
            </div>

            <div
              v-if="isAnswered(entry.quiz_item_id)"
              class="mt-3 rounded-xl border px-4 py-3"
              :class="results[entry.quiz_item_id].is_correct ? 'border-emerald-200 bg-emerald-50/60' : 'border-rose-200 bg-rose-50/60'"
            >
              <div class="flex items-center gap-2 text-[12px] font-semibold" :class="results[entry.quiz_item_id].is_correct ? 'text-emerald-700' : 'text-rose-700'">
                <CheckCircle2 v-if="results[entry.quiz_item_id].is_correct" class="h-4 w-4" />
                <XCircle v-else class="h-4 w-4" />
                {{ results[entry.quiz_item_id].is_correct ? '复习通过，累计两次答对即移出错题本' : `正确答案是 ${results[entry.quiz_item_id].correct_answer}` }}
              </div>
              <p v-if="results[entry.quiz_item_id].explanation" class="mt-1.5 whitespace-pre-wrap text-[12px] leading-6 text-ink-600">
                {{ results[entry.quiz_item_id].explanation }}
              </p>
            </div>
          </article>
        </div>

        <EmptyState
          v-else
          title="复习队列已清空"
          description="当前没有到期的错题。做几道练习，或者去对话让知序生成新的测验。"
        >
          <template #icon><Trophy class="h-6 w-6" /></template>
          <template #action>
            <button class="btn btn-secondary" @click="tab = 'practice'">去练习</button>
          </template>
        </EmptyState>
      </section>
    </div>
  </div>
</template>
