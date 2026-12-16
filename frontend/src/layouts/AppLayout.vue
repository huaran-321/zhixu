<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ChevronDown,
  LayoutDashboard,
  Library,
  ListChecks,
  LogOut,
  MessagesSquare,
  Plus,
  Sparkles,
  Trash2,
} from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useChatStore } from '@/stores/chat'
import { useUiStore } from '@/stores/ui'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import { formatDate } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const chat = useChatStore()
const ui = useUiStore()

const navItems = [
  { name: 'chat', label: '对话', icon: MessagesSquare },
  { name: 'knowledge', label: '知识库', icon: Library },
  { name: 'quiz', label: '测验', icon: ListChecks },
  { name: 'dashboard', label: '学习看板', icon: LayoutDashboard },
]

const expanded = ref(false)
const deleteTarget = ref<number | null>(null)
const deleting = ref(false)

const visibleConversations = computed(() =>
  expanded.value ? chat.conversations : chat.conversations.slice(0, 7),
)
const initials = computed(() => (auth.displayName || 'Z').slice(0, 1).toUpperCase())

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  await Promise.all([auth.fetchMe().catch(() => undefined), chat.loadConversations()])
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
})

function onKeydown(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    newChat()
  }
}

function newChat() {
  chat.startNew()
  if (route.name !== 'chat') router.push('/chat')
}

async function openConversation(id: number) {
  if (chat.streaming) {
    ui.warning('正在生成回答', '请等待当前回答完成后再切换会话')
    return
  }
  if (route.name !== 'chat') await router.push('/chat')
  await chat.openConversation(id)
}

async function confirmDelete() {
  if (deleteTarget.value === null) return
  deleting.value = true
  try {
    await chat.removeConversation(deleteTarget.value)
    ui.success('会话已删除')
  } catch {
    ui.error('删除失败', '请稍后重试')
  } finally {
    deleting.value = false
    deleteTarget.value = null
  }
}
</script>

<template>
  <div class="flex h-screen w-full overflow-hidden bg-canvas">
    <!-- 侧边栏 -->
    <aside
      class="hidden w-[272px] shrink-0 flex-col border-r border-ink-200/60 bg-white/60 px-3 py-4 backdrop-blur-xl min-[960px]:flex"
    >
      <div class="flex items-center gap-2.5 px-2">
        <div
          class="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-base font-semibold text-white shadow-[0_6px_16px_-8px_rgba(90,91,221,.9)]"
        >
          序
        </div>
        <div class="leading-tight">
          <p class="text-[15px] font-semibold tracking-tight text-ink-900">知序 ZhiXu</p>
          <p class="text-[11px] text-ink-400">个人学习助理</p>
        </div>
      </div>

      <button class="btn btn-primary mt-5 w-full justify-start px-3.5" @click="newChat">
        <Plus class="h-4 w-4" />
        新建对话
        <span class="ml-auto text-[11px] font-normal text-white/60">Ctrl K</span>
      </button>

      <nav class="mt-4 space-y-1">
        <router-link
          v-for="item in navItems"
          :key="item.name"
          :to="{ name: item.name }"
          class="nav-item"
          :class="{ 'nav-item-active': route.name === item.name }"
        >
          <component :is="item.icon" class="h-4 w-4" />
          {{ item.label }}
        </router-link>
      </nav>

      <div class="mt-5 flex items-center justify-between px-2">
        <span class="text-[11px] font-medium uppercase tracking-wider text-ink-400">最近对话</span>
        <button
          v-if="chat.conversations.length > 7"
          class="flex items-center gap-0.5 text-[11px] text-ink-400 transition hover:text-brand-600"
          @click="expanded = !expanded"
        >
          {{ expanded ? '收起' : '全部' }}
          <ChevronDown class="h-3 w-3 transition" :class="{ 'rotate-180': expanded }" />
        </button>
      </div>

      <div class="mt-1.5 min-h-0 flex-1 space-y-0.5 overflow-y-auto pr-0.5">
        <div
          v-for="conversation in visibleConversations"
          :key="conversation.id"
          class="group flex cursor-pointer items-start gap-2 rounded-xl px-2.5 py-2 transition"
          :class="
            chat.activeId === conversation.id && route.name === 'chat'
              ? 'bg-brand-50/80 text-brand-800'
              : 'text-ink-600 hover:bg-white hover:shadow-soft'
          "
          @click="openConversation(conversation.id)"
        >
          <div class="min-w-0 flex-1">
            <p class="truncate text-[13px] font-medium leading-5">{{ conversation.title }}</p>
            <p class="mt-0.5 text-[11px] text-ink-400">{{ formatDate(conversation.updated_at) }}</p>
          </div>
          <button
            class="mt-0.5 rounded p-1 text-ink-300 opacity-0 transition hover:bg-rose-50 hover:text-rose-500 group-hover:opacity-100"
            title="删除会话"
            @click.stop="deleteTarget = conversation.id"
          >
            <Trash2 class="h-3.5 w-3.5" />
          </button>
        </div>

        <p v-if="!chat.conversations.length" class="px-2.5 py-3 text-[12px] leading-5 text-ink-400">
          还没有对话记录，点击「新建对话」开始。
        </p>
      </div>

      <div class="mt-2 rounded-xl border border-ink-200/70 bg-white/80 p-2.5">
        <div class="flex items-center gap-2.5">
          <div
            class="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand-100 to-brand-200 text-xs font-semibold text-brand-700"
          >
            {{ initials }}
          </div>
          <div class="min-w-0 flex-1">
            <p class="truncate text-[13px] font-medium text-ink-800">{{ auth.displayName }}</p>
            <p class="flex items-center gap-1 text-[11px] text-ink-400">
              <Sparkles class="h-3 w-3 text-brand-400" />
              {{ auth.profile.level }}
            </p>
          </div>
          <button class="icon-btn h-7 w-7" title="退出登录" @click="auth.logout()">
            <LogOut class="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </aside>

    <!-- 主区域 -->
    <div class="flex min-w-0 flex-1 flex-col">
      <main class="min-h-0 flex-1">
        <router-view />
      </main>

      <!-- 移动端底部导航 -->
      <nav class="flex shrink-0 items-center justify-around border-t border-ink-200 bg-white/90 px-2 py-1.5 backdrop-blur min-[960px]:hidden">
        <button class="flex flex-col items-center gap-0.5 px-3 py-1 text-[11px]" @click="newChat">
          <Plus class="h-5 w-5 text-brand-600" />
          新建
        </button>
        <router-link
          v-for="item in navItems"
          :key="item.name"
          :to="{ name: item.name }"
          class="flex flex-col items-center gap-0.5 px-3 py-1 text-[11px]"
          :class="route.name === item.name ? 'text-brand-600' : 'text-ink-400'"
        >
          <component :is="item.icon" class="h-5 w-5" />
          {{ item.label }}
        </router-link>
      </nav>
    </div>

    <ConfirmDialog
      :open="deleteTarget !== null"
      title="删除这个会话？"
      description="会话中的消息与 Agent 运行记录会一并删除，且不可恢复。学习目标、题库与错题本不受影响。"
      confirm-text="删除"
      danger
      :loading="deleting"
      @cancel="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
