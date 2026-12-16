<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  BookOpen,
  CalendarDays,
  Check,
  CircleSlash,
  Flame,
  LayoutDashboard,
  Loader2,
  RotateCcw,
  Sparkles,
  Target,
  TrendingUp,
  TriangleAlert,
} from 'lucide-vue-next'
import { studyApi } from '@/api'
import { apiError } from '@/api/client'
import { useUiStore } from '@/stores/ui'
import EmptyState from '@/components/ui/EmptyState.vue'
import type { Dashboard, StudyTask } from '@/types'
import { masteryBar, masteryTone, percent, relativeDay } from '@/utils/format'

const router = useRouter()
const ui = useUiStore()

const data = ref<Dashboard | null>(null)
const loading = ref(true)
const error = ref('')
const busyTask = ref<number | null>(null)

const stats = computed(() => data.value?.stats)
const todayProgress = computed(() => {
  const s = stats.value
  if (!s || !s.today_total) return 0
  return s.done_today / s.today_total
})
const activeGoals = computed(() => (data.value?.goals || []).filter((goal) => goal.status === 'active'))
const masteryList = computed(() => (data.value?.mastery || []).filter((item) => item.practice_count > 0 || item.mastery > 0))
const week = computed(() => data.value?.week || [])
const recent = computed(() => data.value?.recent_activity || [])

async function load() {
  error.value = ''
  try {
    data.value = await studyApi.dashboard()
  } catch (err) {
    error.value = apiError(err)
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function toggleTask(task: StudyTask) {
  if (busyTask.value !== null) return
  const next = task.status === 'done' ? 'pending' : 'done'
  busyTask.value = task.id
  try {
    await studyApi.updateTask(task.id, next)
    if (data.value) {
      const patch = (list: StudyTask[]) => {
        const target = list.find((item) => item.id === task.id)
        if (target) target.status = next
      }
      patch(data.value.today_tasks)
      data.value.week.forEach((day) => patch(day.tasks))
      if (next === 'done') {
        data.value.stats.done_today += 1
        data.value.stats.done_tasks += 1
      } else {
        data.value.stats.done_today = Math.max(0, data.value.stats.done_today - 1)
        data.value.stats.done_tasks = Math.max(0, data.value.stats.done_tasks - 1)
      }
      data.value.stats.completion_rate = data.value.stats.total_tasks
        ? data.value.stats.done_tasks / data.value.stats.total_tasks
        : 0
    }
    ui.success(next === 'done' ? '任务已完成' : '已标记为未完成')
  } catch (err) {
    ui.error('更新失败', apiError(err))
  } finally {
    busyTask.value = null
  }
}

const statusStyle: Record<string, string> = {
  done: 'border-emerald-200 bg-emerald-50/70 text-emerald-700',
  pending: 'border-ink-200 bg-white text-ink-700',
  skipped: 'border-ink-200 bg-ink-50 text-ink-400',
}
</script>

<template>
  <div class="h-full overflow-y-auto">
    <div class="mx-auto max-w-6xl px-5 py-6 lg:px-8">
      <header class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 class="text-xl font-semibold tracking-tight text-ink-900">学习看板</h1>
          <p class="mt-1 text-sm text-ink-500">把计划、练习与掌握度放在一处，进度一目了然。</p>
        </div>
        <div class="flex gap-2">
          <button class="btn btn-secondary" :disabled="loading" @click="load">
            <RotateCcw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
            刷新
          </button>
          <button class="btn btn-primary" @click="router.push('/chat')">
            <Sparkles class="h-4 w-4" />
            让知序规划
          </button>
        </div>
      </header>

      <div
        v-if="error"
        class="mt-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[12px] text-rose-700"
      >
        <TriangleAlert class="h-4 w-4 shrink-0" />
        {{ error }}
      </div>

      <div v-if="loading && !data" class="mt-10 flex items-center justify-center gap-2 text-sm text-ink-400">
        <Loader2 class="h-4 w-4 animate-spin" />
        正在加载学习数据…
      </div>

      <template v-else-if="data">
        <!-- 统计卡 -->
        <section class="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <div class="card p-4">
            <div class="flex items-center justify-between">
              <p class="text-[11px] font-medium text-ink-400">今日任务</p>
              <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                <CalendarDays class="h-3.5 w-3.5" />
              </span>
            </div>
            <p class="mt-2 text-2xl font-semibold tabular-nums text-ink-900">
              {{ stats?.done_today ?? 0 }}
              <span class="text-sm font-normal text-ink-400">/ {{ stats?.today_total ?? 0 }}</span>
            </p>
            <div class="mt-2.5 h-1.5 overflow-hidden rounded-full bg-ink-100">
              <div
                class="h-full rounded-full bg-gradient-to-r from-brand-400 to-brand-600 transition-all duration-500"
                :style="{ width: `${Math.round(todayProgress * 100)}%` }"
              ></div>
            </div>
          </div>

          <div class="card p-4">
            <div class="flex items-center justify-between">
              <p class="text-[11px] font-medium text-ink-400">平均掌握度</p>
              <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
                <TrendingUp class="h-3.5 w-3.5" />
              </span>
            </div>
            <p class="mt-2 text-2xl font-semibold tabular-nums" :class="masteryTone(stats?.average_mastery ?? 0)">
              {{ percent(stats?.average_mastery ?? 0) }}
            </p>
            <p class="mt-2 text-[11px] text-ink-400">
              累计完成 {{ stats?.done_tasks ?? 0 }} / {{ stats?.total_tasks ?? 0 }} 个任务
            </p>
          </div>

          <div class="card p-4">
            <div class="flex items-center justify-between">
              <p class="text-[11px] font-medium text-ink-400">待复习错题</p>
              <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-amber-50 text-amber-600">
                <BookOpen class="h-3.5 w-3.5" />
              </span>
            </div>
            <p class="mt-2 text-2xl font-semibold tabular-nums" :class="(stats?.due_mistakes ?? 0) > 0 ? 'text-amber-600' : 'text-ink-900'">
              {{ stats?.due_mistakes ?? 0 }}
            </p>
            <button
              v-if="(stats?.due_mistakes ?? 0) > 0"
              class="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-amber-600 hover:text-amber-700"
              @click="router.push('/quiz')"
            >
              去复习
              <ArrowRight class="h-3 w-3" />
            </button>
            <p v-else class="mt-2 text-[11px] text-ink-400">暂无到期错题</p>
          </div>

          <div class="card p-4">
            <div class="flex items-center justify-between">
              <p class="text-[11px] font-medium text-ink-400">连续学习</p>
              <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-rose-50 text-rose-500">
                <Flame class="h-3.5 w-3.5" />
              </span>
            </div>
            <p class="mt-2 text-2xl font-semibold tabular-nums text-ink-900">
              {{ stats?.streak_days ?? 0 }}
              <span class="text-sm font-normal text-ink-400">天</span>
            </p>
            <p class="mt-2 text-[11px] text-ink-400">
              <template v-if="stats?.accuracy !== null && stats?.accuracy !== undefined">
                累计正确率 {{ percent(stats.accuracy) }} · {{ stats?.total_attempts ?? 0 }} 次作答
              </template>
              <template v-else>完成一次测验即可统计正确率</template>
            </p>
          </div>
        </section>

        <div class="mt-4 grid gap-4 xl:grid-cols-[1.35fr_1fr]">
          <div class="space-y-4">
            <!-- 今日任务 -->
            <section class="card p-4">
              <div class="flex items-center justify-between">
                <div class="flex items-center gap-2">
                  <Target class="h-4 w-4 text-brand-500" />
                  <h2 class="text-sm font-semibold text-ink-800">今日任务</h2>
                </div>
                <span class="chip bg-ink-100 text-ink-500">
                  约 {{ (data.today_tasks || []).reduce((sum, t) => sum + t.est_minutes, 0) }} 分钟
                </span>
              </div>

              <div v-if="data.today_tasks.length" class="mt-3 space-y-2">
                <div
                  v-for="task in data.today_tasks"
                  :key="task.id"
                  class="group flex items-start gap-3 rounded-xl border px-3.5 py-3 transition"
                  :class="statusStyle[task.status] || statusStyle.pending"
                >
                  <button
                    class="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition"
                    :class="
                      task.status === 'done'
                        ? 'border-emerald-400 bg-emerald-500 text-white'
                        : 'border-ink-300 bg-white text-transparent hover:border-brand-400 hover:text-brand-300'
                    "
                    :disabled="busyTask === task.id"
                    @click="toggleTask(task)"
                  >
                    <Loader2 v-if="busyTask === task.id" class="h-3 w-3 animate-spin text-ink-400" />
                    <Check v-else class="h-3 w-3" />
                  </button>

                  <div class="min-w-0 flex-1">
                    <p
                      class="text-[13px] font-medium leading-5"
                      :class="task.status === 'done' ? 'text-ink-400 line-through' : 'text-ink-800'"
                    >
                      {{ task.title }}
                    </p>
                    <p v-if="task.detail" class="mt-0.5 text-[11px] leading-5 text-ink-400">{{ task.detail }}</p>
                    <p class="mt-1 text-[10px] text-ink-400">{{ task.est_minutes }} 分钟</p>
                  </div>
                </div>
              </div>

              <div v-else class="mt-3 rounded-xl border border-dashed border-ink-200 px-4 py-8 text-center">
                <p class="text-[12px] text-ink-400">今天还没有安排任务</p>
                <button class="btn btn-secondary mt-3 text-xs" @click="router.push('/chat')">
                  <Sparkles class="h-3.5 w-3.5" />
                  让知序生成计划
                </button>
              </div>
            </section>

            <!-- 7 天任务 -->
            <section class="card p-4">
              <div class="flex items-center gap-2">
                <LayoutDashboard class="h-4 w-4 text-brand-500" />
                <h2 class="text-sm font-semibold text-ink-800">未来 7 天</h2>
                <span class="ml-auto text-[11px] text-ink-400">
                  共 {{ week.reduce((sum, day) => sum + day.tasks.length, 0) }} 个任务
                </span>
              </div>

              <div class="mt-3 grid grid-cols-7 gap-1.5">
                <div
                  v-for="day in week"
                  :key="day.date"
                  class="rounded-xl border px-1 py-2 text-center transition"
                  :class="
                    day.is_today
                      ? 'border-brand-300 bg-brand-50/70'
                      : day.tasks.length
                        ? 'border-ink-200 bg-white'
                        : 'border-dashed border-ink-200 bg-ink-50/40'
                  "
                >
                  <p class="text-[10px]" :class="day.is_today ? 'font-semibold text-brand-700' : 'text-ink-400'">
                    {{ day.label }}
                  </p>
                  <p class="mt-0.5 text-[10px] tabular-nums" :class="day.is_today ? 'text-brand-600' : 'text-ink-400'">
                    {{ day.date.slice(5).replace('-', '/') }}
                  </p>
                  <p
                    class="mt-1.5 text-[13px] font-semibold tabular-nums"
                    :class="
                      !day.tasks.length
                        ? 'text-ink-300'
                        : day.tasks.every((t) => t.status === 'done')
                          ? 'text-emerald-600'
                          : 'text-ink-800'
                    "
                  >
                    {{ day.tasks.filter((t) => t.status === 'done').length }}/{{ day.tasks.length }}
                  </p>
                </div>
              </div>
            </section>

            <!-- 掌握度 -->
            <section class="card p-4">
              <div class="flex items-center gap-2">
                <TrendingUp class="h-4 w-4 text-brand-500" />
                <h2 class="text-sm font-semibold text-ink-800">知识点掌握度</h2>
              </div>

              <div v-if="masteryList.length" class="mt-3 space-y-2.5">
                <div v-for="point in masteryList.slice(0, 8)" :key="point.id">
                  <div class="flex items-center justify-between text-[12px]">
                    <p class="truncate pr-2 text-ink-700">{{ point.name }}</p>
                    <span class="shrink-0 tabular-nums" :class="masteryTone(point.mastery)">
                      {{ percent(point.mastery) }}
                    </span>
                  </div>
                  <div class="mt-1 h-1.5 overflow-hidden rounded-full bg-ink-100">
                    <div
                      class="h-full rounded-full transition-all duration-500"
                      :class="masteryBar(point.mastery)"
                      :style="{ width: `${Math.max(3, Math.round(point.mastery * 100))}%` }"
                    ></div>
                  </div>
                </div>
              </div>

              <p v-else class="mt-3 rounded-xl border border-dashed border-ink-200 px-4 py-6 text-center text-[12px] text-ink-400">
                完成一次测验后，这里会显示各知识点的掌握程度。
              </p>
            </section>
          </div>

          <div class="space-y-4">
            <!-- 目标 -->
            <section class="card p-4">
              <div class="flex items-center gap-2">
                <Target class="h-4 w-4 text-brand-500" />
                <h2 class="text-sm font-semibold text-ink-800">进行中的目标</h2>
                <span class="ml-auto chip bg-ink-100 text-ink-500">{{ activeGoals.length }}</span>
              </div>

              <div v-if="activeGoals.length" class="mt-3 space-y-3">
                <div v-for="goal in activeGoals" :key="goal.id" class="rounded-xl border border-ink-200/70 p-3">
                  <p class="text-[13px] font-medium leading-5 text-ink-800">{{ goal.title }}</p>
                  <div class="mt-1.5 flex items-center justify-between text-[11px] text-ink-400">
                    <span>
                      {{ goal.done }} / {{ goal.total }} 任务
                      <template v-if="goal.target_date"> · 截止 {{ relativeDay(goal.target_date) }}</template>
                    </span>
                    <span class="font-medium tabular-nums text-brand-600">{{ percent(goal.progress) }}</span>
                  </div>
                  <div class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-ink-100">
                    <div
                      class="h-full rounded-full bg-gradient-to-r from-brand-400 to-brand-600"
                      :style="{ width: `${Math.max(2, Math.round(goal.progress * 100))}%` }"
                    ></div>
                  </div>
                </div>
              </div>

              <p v-else class="mt-3 rounded-xl border border-dashed border-ink-200 px-4 py-6 text-center text-[12px] text-ink-400">
                还没有学习目标，和知序聊聊你的计划吧。
              </p>
            </section>

            <!-- 最近练习 -->
            <section class="card p-4">
              <div class="flex items-center gap-2">
                <BookOpen class="h-4 w-4 text-brand-500" />
                <h2 class="text-sm font-semibold text-ink-800">最近练习</h2>
              </div>

              <div v-if="recent.length" class="mt-3 space-y-2">
                <div v-for="item in recent" :key="item.id" class="flex items-start gap-2.5 rounded-xl bg-ink-50/60 px-3 py-2.5">
                  <span
                    class="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md"
                    :class="item.is_correct ? 'bg-emerald-100 text-emerald-600' : 'bg-rose-100 text-rose-500'"
                  >
                    <Check v-if="item.is_correct" class="h-3 w-3" />
                    <CircleSlash v-else class="h-3 w-3" />
                  </span>
                  <div class="min-w-0 flex-1">
                    <p class="line-clamp-2 text-[12px] leading-5 text-ink-700">{{ item.question }}</p>
                    <p class="mt-0.5 text-[10px] text-ink-400">{{ item.topic }}</p>
                  </div>
                </div>
              </div>

              <div v-else class="mt-3 rounded-xl border border-dashed border-ink-200 px-4 py-6 text-center">
                <p class="text-[12px] text-ink-400">还没有练习记录</p>
                <button class="btn btn-secondary mt-2.5 text-xs" @click="router.push('/quiz')">去测验</button>
              </div>
            </section>

            <EmptyState
              v-if="!data.today_tasks.length && !activeGoals.length && !masteryList.length"
              compact
              title="从第一个目标开始"
              description="告诉知序你想在多长时间内学完什么，它会拆成每日任务并持续跟踪。"
            >
              <template #action>
                <button class="btn btn-primary text-xs" @click="router.push('/chat')">
                  开始规划
                  <ArrowRight class="h-3.5 w-3.5" />
                </button>
              </template>
            </EmptyState>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>
