import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi } from '@/api'
import type { Profile, User } from '@/types'

const TOKEN_KEY = 'zhixu_token'
const USER_KEY = 'zhixu_user'

function readUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? (JSON.parse(raw) as User) : null
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref<User | null>(readUser())
  const profile = ref<Profile>({ level: '未评估', summary: '', facts: [], preferences: [] })
  const loading = ref(false)

  const isAuthed = computed(() => Boolean(token.value))
  const displayName = computed(() => user.value?.nickname || user.value?.email?.split('@')[0] || '同学')

  function setSession(accessToken: string, nextUser: User) {
    token.value = accessToken
    user.value = nextUser
    localStorage.setItem(TOKEN_KEY, accessToken)
    localStorage.setItem(USER_KEY, JSON.stringify(nextUser))
  }

  async function login(email: string, password: string) {
    loading.value = true
    try {
      const data = await authApi.login({ email, password })
      setSession(data.access_token, data.user)
      await fetchMe()
    } finally {
      loading.value = false
    }
  }

  async function register(email: string, password: string, nickname: string) {
    loading.value = true
    try {
      const data = await authApi.register({ email, password, nickname })
      setSession(data.access_token, data.user)
      await fetchMe()
    } finally {
      loading.value = false
    }
  }

  async function fetchMe() {
    if (!token.value) return
    const data = await authApi.me()
    user.value = data.user
    profile.value = data.profile
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
  }

  async function updateProfile(payload: { nickname?: string; level?: string; preferences?: Record<string, unknown> }) {
    const data = await authApi.updateMe(payload)
    user.value = data.user
    profile.value = data.profile
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
  }

  function logout() {
    token.value = ''
    user.value = null
    profile.value = { level: '未评估', summary: '', facts: [], preferences: [] }
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    window.location.href = '/login'
  }

  return {
    token,
    user,
    profile,
    loading,
    isAuthed,
    displayName,
    login,
    register,
    fetchMe,
    updateProfile,
    logout,
  }
})
