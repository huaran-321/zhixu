<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  BookOpenCheck,
  BrainCircuit,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Route,
  Sparkles,
  User,
} from 'lucide-vue-next'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { apiError } from '@/api/client'

const router = useRouter()
const auth = useAuthStore()
const ui = useUiStore()

const mode = ref<'login' | 'register'>('login')
const email = ref('')
const password = ref('')
const nickname = ref('')
const showPassword = ref(false)
const error = ref('')

const isRegister = computed(() => mode.value === 'register')
const loading = computed(() => auth.loading)

function switchMode(next: 'login' | 'register') {
  mode.value = next
  error.value = ''
}

function fillDemo() {
  mode.value = 'login'
  email.value = 'demo@zhixu.ai'
  password.value = 'demo123456'
  error.value = ''
}

async function submit() {
  if (loading.value) return
  error.value = ''
  if (!email.value.trim() || !password.value) {
    error.value = '请填写邮箱和密码'
    return
  }
  if (isRegister.value && password.value.length < 6) {
    error.value = '密码至少 6 位'
    return
  }
  try {
    if (isRegister.value) {
      await auth.register(email.value.trim(), password.value, nickname.value.trim())
      ui.success('欢迎加入知序', '开始建立你的第一个学习目标吧')
    } else {
      await auth.login(email.value.trim(), password.value)
      ui.success(`欢迎回来，${auth.displayName}`)
    }
    router.push('/chat')
  } catch (err) {
    error.value = apiError(err)
  }
}

const features = [
  { icon: Route, title: '先规划，再执行', desc: '把「复习高数」拆成可执行的每一步' },
  { icon: BookOpenCheck, title: '读懂你的资料', desc: '基于本地知识库作答，句句有出处' },
  { icon: BrainCircuit, title: '记得你的进度', desc: '掌握度、错题与学习偏好长期沉淀' },
]
</script>

<template>
  <div class="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
    <!-- 品牌区 -->
    <section class="relative hidden overflow-hidden hero-gradient px-14 py-12 text-white lg:flex lg:flex-col">
      <div class="dot-grid absolute inset-0 opacity-30"></div>
      <div class="absolute -left-20 top-24 h-64 w-64 rounded-full bg-white/10 blur-3xl"></div>
      <div class="absolute -right-10 bottom-10 h-80 w-80 rounded-full bg-cyan-300/20 blur-3xl"></div>

      <div class="relative flex items-center gap-3">
        <div class="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/15 text-lg font-semibold backdrop-blur">
          序
        </div>
        <div>
          <p class="text-lg font-semibold tracking-tight">知序 ZhiXu</p>
          <p class="text-xs text-white/60">个人学习助理</p>
        </div>
      </div>

      <div class="relative mt-20 max-w-lg">
        <div class="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-xs text-white/80">
          <Sparkles class="h-3.5 w-3.5" />
          自主规划 · RAG 知识库 · 长期记忆
        </div>
        <h1 class="mt-6 text-[42px] font-semibold leading-[1.15] tracking-tight">
          让每一次学习，<br />都有章法。
        </h1>
        <p class="mt-5 max-w-md text-[15px] leading-7 text-white/70">
          告诉知序你的目标，它会拆解任务、检索你的资料、出题检验，
          并记住你走过的每一步。
        </p>

        <div class="mt-10 space-y-4">
          <div v-for="item in features" :key="item.title" class="flex items-start gap-4">
            <div class="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10">
              <component :is="item.icon" class="h-4 w-4" />
            </div>
            <div>
              <p class="text-sm font-medium">{{ item.title }}</p>
              <p class="mt-0.5 text-xs text-white/60">{{ item.desc }}</p>
            </div>
          </div>
        </div>
      </div>

      <div class="relative mt-auto flex items-end justify-between gap-6 pt-12">
        <p class="text-[11px] leading-5 text-white/40">
          LangGraph · FastAPI · Vue 3 · PostgreSQL · Qdrant<br />
          课程设计项目 · 2026
        </p>
        <div class="glass animate-float-slow rounded-2xl px-4 py-3 text-white shadow-lg">
          <p class="text-[10px] uppercase tracking-wider text-white/50">今日进度</p>
          <p class="mt-1 text-2xl font-semibold">3 / 5</p>
          <p class="text-[11px] text-white/60">任务已完成 · 连续 6 天</p>
        </div>
      </div>
    </section>

    <!-- 表单区 -->
    <section class="flex items-center justify-center bg-canvas px-6 py-10">
      <div class="w-full max-w-[400px] animate-fade-up">
        <div class="mb-8 flex items-center gap-2.5 lg:hidden">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-base font-semibold text-white">
            序
          </div>
          <div>
            <p class="text-base font-semibold text-ink-900">知序 ZhiXu</p>
            <p class="text-[11px] text-ink-400">个人学习助理</p>
          </div>
        </div>

        <h2 class="text-2xl font-semibold tracking-tight text-ink-900">
          {{ isRegister ? '创建你的学习空间' : '欢迎回来' }}
        </h2>
        <p class="mt-1.5 text-sm text-ink-500">
          {{ isRegister ? '只需一个邮箱，30 秒完成注册。' : '继续你的学习计划与知识积累。' }}
        </p>

        <div class="mt-6 grid grid-cols-2 gap-1 rounded-xl bg-ink-100/80 p-1">
          <button
            class="rounded-lg py-2 text-sm font-medium transition"
            :class="!isRegister ? 'bg-white text-ink-900 shadow-soft' : 'text-ink-500 hover:text-ink-700'"
            @click="switchMode('login')"
          >
            登录
          </button>
          <button
            class="rounded-lg py-2 text-sm font-medium transition"
            :class="isRegister ? 'bg-white text-ink-900 shadow-soft' : 'text-ink-500 hover:text-ink-700'"
            @click="switchMode('register')"
          >
            注册
          </button>
        </div>

        <form class="mt-6 space-y-4" @submit.prevent="submit">
          <div v-if="isRegister">
            <label class="label">昵称（可选）</label>
            <div class="relative">
              <User class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
              <input v-model="nickname" class="input pl-10" placeholder="怎么称呼你" maxlength="32" />
            </div>
          </div>

          <div>
            <label class="label">邮箱</label>
            <div class="relative">
              <Mail class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
              <input
                v-model="email"
                type="email"
                class="input pl-10"
                placeholder="you@example.com"
                autocomplete="email"
              />
            </div>
          </div>

          <div>
            <label class="label">密码</label>
            <div class="relative">
              <Lock class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
              <input
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                class="input px-10"
                placeholder="至少 6 位"
                :autocomplete="isRegister ? 'new-password' : 'current-password'"
              />
              <button
                type="button"
                class="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-ink-400 transition hover:bg-ink-100 hover:text-ink-700"
                @click="showPassword = !showPassword"
              >
                <EyeOff v-if="showPassword" class="h-4 w-4" />
                <Eye v-else class="h-4 w-4" />
              </button>
            </div>
          </div>

          <div v-if="error" class="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs leading-5 text-rose-600">
            {{ error }}
          </div>

          <button type="submit" class="btn btn-primary w-full py-3" :disabled="loading">
            {{ loading ? '请稍候…' : isRegister ? '创建账号并开始' : '登录' }}
            <ArrowRight v-if="!loading" class="h-4 w-4" />
          </button>
        </form>

        <div class="mt-6 rounded-xl border border-ink-200/70 bg-white p-3.5">
          <div class="flex items-start gap-2.5">
            <div class="mt-0.5 flex h-7 w-7 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <Sparkles class="h-3.5 w-3.5" />
            </div>
            <div class="min-w-0 flex-1">
              <p class="text-xs font-medium text-ink-700">课程演示账号</p>
              <p class="mt-0.5 text-[11px] text-ink-400">demo@zhixu.ai / demo123456</p>
            </div>
            <button class="shrink-0 text-[11px] font-medium text-brand-600 hover:text-brand-700" @click="fillDemo">
              一键填入
            </button>
          </div>
        </div>

        <p class="mt-6 text-center text-[11px] leading-5 text-ink-400">
          登录即表示你同意本项目仅用于课程演示，数据保存在本地数据库。
        </p>
      </div>
    </section>
  </div>
</template>
