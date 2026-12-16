<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  BarChart3,
  BookOpen,
  BrainCircuit,
  GraduationCap,
  ListChecks,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  Quote,
  Route,
  Sparkles,
  Timer,
} from 'lucide-vue-next'
import ChatComposer from '@/components/chat/ChatComposer.vue'
import MessageItem from '@/components/chat/MessageItem.vue'
import PlanTimeline from '@/components/chat/PlanTimeline.vue'
import { useAuthStore } from '@/stores/auth'
import { useChatStore } from '@/stores/chat'
import { kbApi } from '@/api'
import type { KbStats } from '@/types'
import { greeting, percent } from '@/utils/format'

const chat = useChatStore()
const auth = useAuthStore()

const scrollEl = ref<HTMLElement | null>(null)
const composer = ref<InstanceType<typeof ChatComposer> | null>(null)
const kbStats = ref<KbStats | null>(null)
const showPanel = ref(true)
const tab = ref<'plan' | 'citations' | 'memory'>('plan')

const suggestions = [
  {
    icon: Route,
    title: '制定复习计划',
    prompt: '帮我制定一份 4 周高等数学复习计划，每天 30 分钟，重点是极限与导数',
    tone: 'from-brand-50 to-brand-100/60 text-brand-700',
  },
  {
    icon: BookOpen,
    title: '基于资料讲解',
    prompt: '用我上传的笔记解释泰勒展开，并给一个具体例子',
    tone: 'from-teal-50 to-emerald-100/60 text-teal-700',
  },
  {
    icon: ListChecks,
    title: '生成一套题',
    prompt: '根据我的资料出 5 道线性代数单选题，中等难度',
    tone: 'from-amber-50 to-orange-100/60 text-amber-700',
  },
  {
    icon: BarChart3,
    title: '复盘学习情况',
    prompt: '我最近学得怎么样？哪些知识点比较薄弱？',
    tone: 'from-rose-50 to-pink-100/60 text-rose-700',
  },
]

const title = computed(() => chat.activeConversation?.title || '新的对话')

onMounted(async () => {
  kbStats.value = await kbApi.stats().catch(() => null)
  await nextTick()
  composer.value?.focus()
})

watch(
  () => [chat.messages.length, chat.messages[chat.messages.length - 1]?.content, chat.stage],
  async () => {
    await nextTick()
    if (scrollEl.value) {
      scrollEl.value.scrollTop = scrollEl.value.scrollHeight
    }
  },
)

watch(
  () => chat.steps.length,
  (length) => {
    if (length && tab.value === 'plan') tab.value = 'plan'
  },
)

async function handleSend(value: string) {
  tab.value = 'plan'
  await chat.send(value)
  composer.value?.focus()
}

function newChat() {
  chat.startNew()
  nextTick(() => composer.value?.focus())
}
</script>

<template>
  <div class="flex h-full min-h-0">
    <!-- 对话主列 -->
    <section class="flex min-w-0 flex-1 flex-col">
      <header class="flex items-center justify-between gap-3 border-b border-ink-200/60 bg-white/70 px-5 py-3 backdrop-blur">
        <div class="flex min-w-0 items-center gap-3">
          <div class="min-w-0">
            <h1 class="truncate text-[15px] font-semibold tracking-tight text-ink-900">{{ title }}</h1>
            <div class="mt-1 flex flex-wrap items-center gap-1.5">
              <span class="chip bg-brand-50 text-brand-600">
                <Sparkles class="h-3 w-3" />
                DeepSeek
              </span>
              <span class="chip bg-ink-100 text-ink-500">
                <BookOpen class="h-3 w-3" />
                知识库 {{ kbStats?.ready_documents ?? 0 }} 篇
              </span>
              <span v-if="chat.memory?.level && chat.memory.level !== '未评估'" class="chip bg-emerald-50 text-emerald-600">
                水平 {{ chat.memory.level }}
              </span>
            </div>
          </div>
        </div>

        <div class="flex shrink-0 items-center gap-1">
          <button class="icon-btn" title="新建对话" @click="newChat">
            <Plus class="h-4 w-4" />
          </button>
          <button class="icon-btn" title="切换右侧面板" @click="showPanel = !showPanel">
            <PanelRightClose v-if="showPanel" class="h-4 w-4" />
            <PanelRightOpen v-else class="h-4 w-4" />
          </button>
        </div>
      </header>

      <!-- 消息区 -->
      <div ref="scrollEl" class="min-h-0 flex-1 overflow-y-auto">
        <div v-if="!chat.messages.length" class="mx-auto flex h-full max-w-3xl flex-col justify-center px-5 py-10">
          <div class="animate-fade-up">
            <div class="flex items-center gap-3">
              <div class="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 text-lg font-semibold text-white shadow-[0_10px_24px_-12px_rgba(90,91,221,.9)]">
                序
              </div>
              <div>
                <p class="text-xs font-medium text-brand-600">{{ greeting() }}，{{ auth.displayName }}</p>
                <h2 class="mt-0.5 text-2xl font-semibold tracking-tight text-ink-900">今天想学点什么？</h2>
              </div>
            </div>

            <p class="mt-4 max-w-xl text-sm leading-6 text-ink-500">
              我会先把你的需求拆成可执行的步骤，再逐步检索资料、制定计划或出题；
              工具出错时会自动重试或换方案，并如实告诉你结果。
            </p>

            <div class="mt-8 grid gap-3 sm:grid-cols-2">
              <button
                v-for="item in suggestions"
                :key="item.title"
                class="group card card-hover flex items-start gap-3 p-4 text-left"
                @click="handleSend(item.prompt)"
              >
                <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br" :class="item.tone">
                  <component :is="item.icon" class="h-4 w-4" />
                </span>
                <span class="min-w-0">
                  <span class="block text-[13px] font-semibold text-ink-800">{{ item.title }}</span>
                  <span class="mt-1 block text-[12px] leading-5 text-ink-500">{{ item.prompt }}</span>
                </span>
              </button>
            </div>

            <div class="mt-6 flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-ink-200 bg-white/60 px-4 py-3 text-[11px] text-ink-400">
              <span class="inline-flex items-center gap-1.5"><BrainCircuit class="h-3.5 w-3.5 text-brand-400" /> 长期记忆已就绪</span>
              <span class="h-3 w-px bg-ink-200"></span>
              <span class="inline-flex items-center gap-1.5"><GraduationCap class="h-3.5 w-3.5 text-brand-400" /> 共 {{ chat.conversations.length }} 个会话</span>
              <span class="h-3 w-px bg-ink-200"></span>
              <span>上传资料后，回答会自动带上出处</span>
            </div>
          </div>
        </div>

        <div v-else class="mx-auto max-w-3xl space-y-6 px-5 py-6">
          <MessageItem
            v-for="(message, index) in chat.messages"
            :key="message.id"
            :message="message"
            :streaming="chat.streaming"
            :stage="chat.stage"
          />
        </div>
      </div>

      <!-- 输入区 -->
      <div class="shrink-0 border-t border-ink-200/60 bg-white/70 px-4 py-3 backdrop-blur">
        <div class="mx-auto max-w-3xl">
          <div
            v-if="chat.error"
            class="mb-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-[12px] text-rose-600"
          >
            {{ chat.error }}
          </div>
          <ChatComposer
            ref="composer"
            :streaming="chat.streaming"
            @send="handleSend"
            @stop="chat.stop()"
          />
          <p class="mt-1.5 text-center text-[10px] text-ink-400">
            知序会调用工具并产生真实操作，重要结论请自行核对。
          </p>
        </div>
      </div>
    </section>

    <!-- 右侧面板 -->
    <aside
      v-if="showPanel"
      class="hidden w-[336px] shrink-0 flex-col border-l border-ink-200/60 bg-white/50 backdrop-blur xl:flex"
    >
      <div class="flex shrink-0 items-center gap-1 border-b border-ink-200/60 px-3 py-2.5">
        <button
          v-for="item in [
            { key: 'plan', label: '计划', icon: Route },
            { key: 'citations', label: '引用', icon: Quote },
            { key: 'memory', label: '记忆', icon: BrainCircuit },
          ]"
          :key="item.key"
          class="flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-[12px] font-medium transition"
          :class="tab === item.key ? 'bg-white text-brand-700 shadow-soft' : 'text-ink-500 hover:text-ink-800'"
          @click="tab = (item.key as any)"
        >
          <component :is="item.icon" class="h-3.5 w-3.5" />
          {{ item.label }}
        </button>
      </div>

      <div class="min-h-0 flex-1 overflow-y-auto p-3.5">
        <!-- 计划 -->
        <div v-if="tab === 'plan'">
          <PlanTimeline
            v-if="chat.plan?.steps.length"
            :plan="chat.plan"
            :steps="chat.steps"
            :streaming="chat.streaming"
            :replan-notice="chat.replanNotice"
          />
          <div v-else class="rounded-xl border border-dashed border-ink-200 px-4 py-10 text-center">
            <Route class="mx-auto h-6 w-6 text-ink-300" />
            <p class="mt-2 text-[12px] text-ink-400">发起一次会调用工具的任务后，<br />这里会实时显示执行计划。</p>
          </div>
        </div>

        <!-- 引用 -->
        <div v-else-if="tab === 'citations'" class="space-y-2">
          <div
            v-for="item in chat.citations"
            :key="item.ref"
            class="rounded-xl border border-ink-200/70 bg-white p-3 shadow-soft"
          >
            <div class="flex items-center gap-1.5">
              <span class="flex h-5 w-5 items-center justify-center rounded-md bg-brand-50 text-[10px] font-semibold text-brand-600">
                {{ item.ref }}
              </span>
              <p class="truncate text-[12px] font-medium text-ink-700">{{ item.source }}</p>
              <span v-if="item.page" class="ml-auto shrink-0 text-[10px] text-ink-400">第 {{ item.page }} 页</span>
            </div>
            <p class="mt-2 line-clamp-4 text-[11px] leading-5 text-ink-500">{{ item.snippet }}</p>
            <p v-if="item.score" class="mt-1.5 text-[10px] text-ink-400">相关度 {{ item.score }}</p>
          </div>
          <div v-if="!chat.citations.length" class="rounded-xl border border-dashed border-ink-200 px-4 py-10 text-center">
            <Quote class="mx-auto h-6 w-6 text-ink-300" />
            <p class="mt-2 text-[12px] text-ink-400">引用会显示在这里，<br />点击可查看原文片段。</p>
          </div>
        </div>

        <!-- 记忆 -->
        <div v-else class="space-y-3">
          <div class="rounded-xl border border-ink-200/70 bg-white p-3.5 shadow-soft">
            <div class="flex items-center gap-2">
              <BrainCircuit class="h-4 w-4 text-brand-500" />
              <p class="text-[12px] font-semibold text-ink-800">长期画像</p>
              <span class="ml-auto chip bg-brand-50 text-brand-600">{{ chat.memory?.level || auth.profile.level }}</span>
            </div>
            <p class="mt-2 text-[11px] leading-5 text-ink-500">
              {{ chat.memory?.profile || auth.profile.summary || '还没有形成画像，多聊几轮后我会记住你的目标与偏好。' }}
            </p>
          </div>

          <div v-if="chat.memory?.facts?.length" class="rounded-xl border border-ink-200/70 bg-white p-3.5 shadow-soft">
            <p class="text-[12px] font-semibold text-ink-800">记住的事实</p>
            <ul class="mt-2 space-y-1.5">
              <li v-for="fact in chat.memory.facts" :key="fact" class="flex gap-1.5 text-[11px] leading-5 text-ink-500">
                <span class="mt-2 h-1 w-1 shrink-0 rounded-full bg-brand-400"></span>
                {{ fact }}
              </li>
            </ul>
          </div>

          <div v-if="chat.memory?.recalled?.length" class="rounded-xl border border-ink-200/70 bg-white p-3.5 shadow-soft">
            <p class="text-[12px] font-semibold text-ink-800">本轮召回</p>
            <ul class="mt-2 space-y-1.5">
              <li v-for="item in chat.memory.recalled" :key="item" class="rounded-lg bg-ink-50 px-2.5 py-1.5 text-[11px] leading-5 text-ink-500">
                {{ item }}
              </li>
            </ul>
          </div>

          <div class="rounded-xl border border-dashed border-ink-200 px-3 py-3 text-[10px] leading-5 text-ink-400">
            短期记忆：最近 12 条消息 + 会话摘要；<br />
            长期记忆：user_profiles 表 + Qdrant memories 向量库。
          </div>
        </div>
      </div>

      <div class="shrink-0 border-t border-ink-200/60 px-3.5 py-2.5 text-[10px] text-ink-400">
        本会话 {{ chat.messages.length }} 条消息 · 实时同步
      </div>
    </aside>
  </div>
</template>
