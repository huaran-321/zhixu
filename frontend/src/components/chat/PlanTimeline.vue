<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  CheckCircle2,
  ChevronDown,
  CircleDashed,
  Loader2,
  Route,
  Wrench,
  XCircle,
} from 'lucide-vue-next'
import type { StepResult } from '@/types'

interface PanelStep {
  id: number
  title: string
  tool: string
  status?: string
  reason?: string
}

const props = withDefaults(
  defineProps<{
    plan: { thought?: string; steps?: PanelStep[] } | null
    steps?: StepResult[]
    streaming?: boolean
    replanNotice?: string
    compact?: boolean
  }>(),
  { steps: () => [], streaming: false, replanNotice: '', compact: false },
)

const open = ref(true)
const merged = computed(() =>
  (props.plan?.steps || []).map((step) => {
    const result = props.steps.find((item) => item.step_id === step.id)
    return {
      ...step,
      status: result?.status || step.status || 'pending',
      summary: result?.summary,
      error: result?.error,
      hint: result?.hint,
      latency_ms: result?.latency_ms,
      attempts: result?.attempts,
    }
  }),
)

const steps = computed(() => merged.value)
const hasPlan = computed(() => Boolean(props.plan && (props.plan.steps?.length || 0) > 0))

function dotClass(status?: string): string {
  if (status === 'success') return 'border-emerald-200 text-emerald-500'
  if (status === 'failed') return 'border-rose-200 text-rose-500'
  if (status === 'running') return 'border-brand-200 text-brand-500'
  return 'border-ink-200 text-ink-400'
}

function isPending(status?: string): boolean {
  return status !== 'success' && status !== 'failed'
}

watch(
  () => props.steps.length,
  (length, previous) => {
    if (length !== previous) open.value = true
  },
)

const toolLabels: Record<string, string> = {
  knowledge_search: '知识库检索',
  quiz_generate: '生成测验',
  study_plan_create: '制定计划',
  progress_report: '进度汇总',
  mistake_book: '错题本',
  calculator: '计算器',
}
</script>

<template>
  <div
    v-if="hasPlan"
    class="overflow-hidden rounded-2xl border border-ink-200/80 bg-gradient-to-b from-white to-ink-50/50"
  >
    <button
      class="flex w-full items-center gap-2.5 px-3.5 py-2.5 text-left transition hover:bg-white/60"
      @click="open = !open"
    >
      <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
        <Route class="h-3.5 w-3.5" />
      </span>
      <span class="text-[13px] font-semibold text-ink-800">执行计划</span>
      <span class="chip bg-ink-100 text-ink-500">{{ merged.length }} 步</span>
      <span
        v-if="streaming"
        class="chip bg-brand-50 text-brand-600"
      >
        <Loader2 class="h-3 w-3 animate-spin" />
        进行中
      </span>
      <span v-if="replanNotice" class="chip bg-amber-50 text-amber-700">已自动修复</span>
      <ChevronDown class="ml-auto h-4 w-4 text-ink-400 transition" :class="{ 'rotate-180': open }" />
    </button>

    <div v-show="open" class="border-t border-ink-200/60 px-3.5 py-3">
      <p v-if="plan?.thought" class="mb-2.5 text-[12px] leading-5 text-ink-500">
        {{ plan.thought }}
      </p>

      <ol class="space-y-0">
        <li v-for="(step, index) in steps" :key="step.id" class="flex gap-3">
          <div class="flex flex-col items-center">
            <span
              class="z-10 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border bg-white"
              :class="dotClass(step.status)"
            >
              <CheckCircle2 v-if="step.status === 'success'" class="h-3.5 w-3.5" />
              <XCircle v-else-if="step.status === 'failed'" class="h-3.5 w-3.5" />
              <Loader2 v-else-if="step.status === 'running'" class="h-3 w-3 animate-spin" />
              <CircleDashed v-else class="h-3.5 w-3.5 text-ink-300" />
            </span>
            <span
              v-if="index < steps.length - 1"
              class="w-px flex-1 bg-ink-200/80"
              :class="{ 'min-h-[14px]': isPending(step.status) }"
            ></span>
          </div>

          <div class="min-w-0 flex-1 pb-3.5">
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span
                class="text-[13px] font-medium"
                :class="step.status === 'failed' ? 'text-rose-700' : 'text-ink-800'"
              >
                {{ step.title }}
              </span>
              <span class="inline-flex items-center gap-1 rounded-md bg-ink-100/80 px-1.5 py-0.5 text-[10px] text-ink-500">
                <Wrench class="h-2.5 w-2.5" />
                {{ toolLabels[step.tool] || step.tool }}
              </span>
              <span v-if="step.attempts && step.attempts > 1" class="chip bg-amber-50 text-amber-700">
                重试 {{ step.attempts - 1 }} 次
              </span>
              <span v-if="step.latency_ms" class="ml-auto text-[10px] tabular-nums text-ink-400">
                {{ (step.latency_ms / 1000).toFixed(1) }}s
              </span>
            </div>

            <p v-if="step.status === 'success' && step.summary" class="mt-1 text-[12px] leading-5 text-ink-500">
              {{ step.summary }}
            </p>
            <p v-else-if="step.status === 'failed'" class="mt-1 text-[12px] leading-5 text-rose-500">
              {{ step.error }}
              <span v-if="step.hint" class="text-ink-400">· {{ step.hint }}</span>
            </p>
            <p v-else-if="step.status === 'running'" class="mt-1 text-[12px] text-ink-400">
              执行中…
            </p>
            <p v-else class="mt-1 text-[12px] text-ink-400">等待执行</p>
          </div>
        </li>
      </ol>
    </div>
  </div>
</template>
