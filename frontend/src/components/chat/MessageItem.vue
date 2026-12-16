<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  Copy,
  Sparkles,
  Timer,
  User as UserIcon,
} from 'lucide-vue-next'
import MarkdownView from '@/components/ui/MarkdownView.vue'
import PlanTimeline from '@/components/chat/PlanTimeline.vue'
import CitationList from '@/components/chat/CitationList.vue'
import type { Message } from '@/types'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{ message: Message; streaming?: boolean; stage?: string }>()
const auth = useAuthStore()
const router = useRouter()

const copied = ref(false)
const isUser = computed(() => props.message.role === 'user')
const plan = computed(() => props.message.meta?.plan || null)
const steps = computed(() => props.message.meta?.steps || [])
const citations = computed(() => props.message.meta?.citations || [])
const warnings = computed(() => props.message.meta?.warnings || [])
const artifacts = computed(() =>
  steps.value.map((item) => item.artifact).filter(Boolean) as { type: string; goal_id?: number; quiz_ids?: number[] }[],
)
const showTimeline = computed(() => Boolean(plan.value?.steps?.length))
const waiting = computed(() => props.message.pending && !props.message.content)

const assistantInitial = computed(() => (auth.displayName || 'Z').slice(0, 1).toUpperCase())

async function copy() {
  try {
    await navigator.clipboard.writeText(props.message.content)
    copied.value = true
    window.setTimeout(() => (copied.value = false), 1600)
  } catch {
    /* ignore */
  }
}
</script>

<template>
  <div class="flex gap-3 animate-fade-up" :class="isUser ? 'flex-row-reverse' : ''">
    <!-- 头像 -->
    <div
      v-if="isUser"
      class="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-ink-100 text-[11px] font-semibold text-ink-600"
    >
      {{ assistantInitial }}
    </div>
    <div
      v-else
      class="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-[13px] font-semibold text-white shadow-[0_4px_12px_-6px_rgba(90,91,221,.9)]"
    >
      序
    </div>

    <div class="min-w-0 flex-1" :class="isUser ? 'flex flex-col items-end' : ''">
      <!-- 用户消息 -->
      <div
        v-if="isUser"
        class="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-tr-md bg-gradient-to-b from-brand-500 to-brand-600 px-4 py-2.5 text-[14px] leading-6 text-white shadow-[0_8px_20px_-14px_rgba(90,91,221,.9)]"
      >
        {{ message.content }}
      </div>

      <!-- 助手消息 -->
      <template v-else>
        <PlanTimeline
          v-if="showTimeline"
          :plan="plan"
          :steps="steps"
          :streaming="streaming && message.pending"
          class="mb-3"
        />

        <div
          v-if="message.content"
          class="rounded-2xl rounded-tl-md border border-ink-200/60 bg-white px-4 py-3 shadow-soft"
        >
          <MarkdownView :content="message.content" />
          <span v-if="streaming && message.pending" class="ml-0.5 inline-block h-4 w-[2px] animate-blink bg-brand-500 align-middle"></span>
        </div>

        <div
          v-else-if="waiting"
          class="inline-flex items-center gap-2.5 rounded-2xl rounded-tl-md border border-ink-200/60 bg-white px-4 py-3 shadow-soft"
        >
          <span class="flex gap-1">
            <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-brand-400 [animation-delay:-0.3s]"></span>
            <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-brand-400 [animation-delay:-0.15s]"></span>
            <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-brand-400"></span>
          </span>
          <span class="text-[12px] text-ink-500">{{ stage || '正在思考…' }}</span>
        </div>

        <CitationList :citations="citations" />

        <div v-if="warnings.length" class="mt-3 space-y-1.5">
          <div
            v-for="(warning, index) in warnings"
            :key="index"
            class="flex items-start gap-2 rounded-xl border border-amber-200/80 bg-amber-50/80 px-3 py-2"
          >
            <AlertTriangle class="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
            <p class="text-[12px] leading-5 text-amber-800">{{ warning }}</p>
          </div>
        </div>

        <div v-if="artifacts.length" class="mt-3 flex flex-wrap gap-2">
          <button
            v-for="(artifact, index) in artifacts"
            :key="index"
            class="inline-flex items-center gap-1.5 rounded-xl border border-brand-200 bg-brand-50/60 px-3 py-1.5 text-[12px] font-medium text-brand-700 transition hover:bg-brand-100"
            @click="router.push(artifact.type === 'quiz' ? '/quiz' : '/dashboard')"
          >
            {{ artifact.type === 'quiz' ? '去测验页作答' : '查看学习计划' }}
            <ArrowUpRight class="h-3.5 w-3.5" />
          </button>
        </div>

        <div v-if="!message.pending" class="mt-2 flex items-center gap-3 px-0.5 text-[11px] text-ink-400">
          <span v-if="message.meta?.latency_ms" class="inline-flex items-center gap-1">
            <Timer class="h-3 w-3" />
            {{ (message.meta.latency_ms / 1000).toFixed(1) }}s
          </span>
          <span v-if="steps.length">{{ steps.length }} 个步骤</span>
          <span v-if="message.meta?.replans">自动修复 {{ message.meta.replans }} 次</span>
          <button
            class="inline-flex items-center gap-1 transition hover:text-brand-600"
            @click="copy"
          >
            <Check v-if="copied" class="h-3 w-3" />
            <Copy v-else class="h-3 w-3" />
            {{ copied ? '已复制' : '复制' }}
          </button>
        </div>
      </template>
    </div>
  </div>
</template>
