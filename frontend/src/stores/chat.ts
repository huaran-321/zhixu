import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { convApi } from '@/api'
import { streamChat } from '@/api/sse'
import type { AssistantMeta, Citation, Conversation, Message, StepResult } from '@/types'

interface PanelPlan {
  thought?: string
  steps: { id: number; title: string; tool: string; status?: string; reason?: string }[]
}

interface MemoryInfo {
  profile?: string
  level?: string
  facts?: string[]
  recalled?: string[]
}

export const useChatStore = defineStore('chat', () => {
  const conversations = ref<Conversation[]>([])
  const activeId = ref<number | null>(null)
  const messages = ref<Message[]>([])
  const loading = ref(false)
  const streaming = ref(false)
  const stage = ref('')
  const error = ref('')

  const plan = ref<PanelPlan | null>(null)
  const steps = ref<StepResult[]>([])
  const citations = ref<Citation[]>([])
  const warnings = ref<string[]>([])
  const memory = ref<MemoryInfo | null>(null)
  const replanNotice = ref('')

  let controller: AbortController | null = null

  const activeConversation = computed(
    () => conversations.value.find((item) => item.id === activeId.value) || null,
  )

  function resetPanel() {
    plan.value = null
    steps.value = []
    citations.value = []
    warnings.value = []
    memory.value = null
    replanNotice.value = ''
    stage.value = ''
    error.value = ''
  }

  function applyMeta(meta?: AssistantMeta) {
    if (!meta) return
    if (meta.plan) {
      plan.value = {
        thought: meta.plan.thought || '',
        steps: (meta.plan.steps || []).map((item) => ({ ...item })),
      }
    }
    steps.value = (meta.steps || []).map((item) => ({ ...item }))
    citations.value = (meta.citations || []).map((item) => ({ ...item }))
    warnings.value = [...(meta.warnings || [])]
  }

  async function loadConversations() {
    try {
      conversations.value = await convApi.list()
    } catch {
      /* 侧边栏失败不阻塞主流程 */
    }
  }

  async function openConversation(id: number) {
    if (streaming.value) return
    loading.value = true
    try {
      const data = await convApi.detail(id)
      activeId.value = id
      messages.value = data.messages.map((item) => ({ ...item }))
      resetPanel()
      for (let index = messages.value.length - 1; index >= 0; index -= 1) {
        if (messages.value[index].role === 'assistant') {
          applyMeta(messages.value[index].meta)
          break
        }
      }
    } finally {
      loading.value = false
    }
  }

  function startNew() {
    if (streaming.value) return
    activeId.value = null
    messages.value = []
    resetPanel()
  }

  function updateStep(payload: any) {
    const index = steps.value.findIndex((item) => item.step_id === payload.id)
    const patch: StepResult = {
      step_id: payload.id,
      title: payload.title,
      tool: payload.tool,
      status: payload.status,
      summary: payload.summary,
      error: payload.error,
      hint: payload.hint,
      latency_ms: payload.latency_ms,
      attempts: payload.attempts,
      preview: payload.preview,
      artifact: payload.artifact,
    }
    if (index === -1) {
      steps.value.push(patch)
    } else {
      steps.value[index] = { ...steps.value[index], ...patch }
    }
  }

  async function send(raw: string) {
    const content = raw.trim()
    if (!content || streaming.value) return

    resetPanel()
    const stamp = Date.now()
    messages.value.push({ id: `u-${stamp}`, role: 'user', content })

    const assistant: Message = {
      id: `a-${stamp}`,
      role: 'assistant',
      content: '',
      pending: true,
      meta: { plan: { thought: '', steps: [] }, steps: [], citations: [], warnings: [] },
    }
    messages.value.push(assistant)

    streaming.value = true
    controller = new AbortController()

    try {
      await streamChat(
        { content, conversation_id: activeId.value },
        {
          meta: (data) => {
            activeId.value = data.conversation_id
          },
          memory: (data) => {
            memory.value = data
          },
          stage: (data) => {
            stage.value = data.text || ''
          },
          plan: (data) => {
            plan.value = {
              thought: data.thought || '',
              steps: (data.steps || []).map((item: any) => ({ ...item })),
            }
            assistant.meta!.plan = plan.value
          },
          step: (data) => {
            updateStep(data)
            assistant.meta!.steps = steps.value.map((item) => ({ ...item }))
          },
          replan: (data) => {
            replanNotice.value = data.reason || '检测到异常，已自动调整计划'
            if (plan.value) {
              plan.value.steps = [...plan.value.steps, ...(data.steps || [])]
              assistant.meta!.plan = plan.value
            }
          },
          citations: (data) => {
            citations.value = data.citations || []
            assistant.meta!.citations = citations.value
          },
          warning: (data) => {
            if (data.message) warnings.value.push(data.message)
            if (Array.isArray(data.messages)) warnings.value.push(...data.messages)
            warnings.value = Array.from(new Set(warnings.value))
            assistant.meta!.warnings = [...warnings.value]
          },
          token: (data) => {
            assistant.content += data.delta || ''
          },
          done: (data) => {
            assistant.id = data.message_id
            assistant.pending = false
            assistant.meta!.latency_ms = data.latency_ms
          },
          error: (data) => {
            error.value = data.message || '处理失败'
            if (!assistant.content) assistant.content = data.message || '处理失败，请重试'
          },
        },
        controller.signal,
      )
    } catch (err: any) {
      if (err?.name !== 'AbortError') {
        error.value = err?.message || '网络异常，请稍后重试'
        if (!assistant.content) assistant.content = '连接中断，请检查后端服务后重试。'
      }
    } finally {
      streaming.value = false
      stage.value = ''
      assistant.pending = false
      controller = null
      if (activeId.value) await loadConversations()
    }
  }

  function stop() {
    controller?.abort()
    streaming.value = false
    stage.value = ''
  }

  async function removeConversation(id: number) {
    await convApi.remove(id)
    conversations.value = conversations.value.filter((item) => item.id !== id)
    if (activeId.value === id) startNew()
  }

  return {
    conversations,
    activeId,
    messages,
    loading,
    streaming,
    stage,
    error,
    plan,
    steps,
    citations,
    warnings,
    memory,
    replanNotice,
    activeConversation,
    loadConversations,
    openConversation,
    startNew,
    send,
    stop,
    removeConversation,
    resetPanel,
  }
})
