<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  AlertCircle,
  CheckCircle2,
  Database,
  FileText,
  Layers,
  Loader2,
  Trash2,
  Type,
  UploadCloud,
} from 'lucide-vue-next'
import { kbApi } from '@/api'
import { apiError } from '@/api/client'
import { useUiStore } from '@/stores/ui'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { formatBytes, formatDate } from '@/utils/format'
import type { KbDocument, KbStats } from '@/types'

const ui = useUiStore()

const documents = ref<KbDocument[]>([])
const stats = ref<KbStats | null>(null)
const loading = ref(true)
const uploading = ref(false)
const dragOver = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const deleteTarget = ref<KbDocument | null>(null)
const deleting = ref(false)

let timer: number | undefined

const processing = computed(() => documents.value.filter((item) => item.status === 'processing').length)

async function refresh() {
  const [docs, nextStats] = await Promise.all([kbApi.list(), kbApi.stats()])
  documents.value = docs
  stats.value = nextStats
}

function startPolling() {
  stopPolling()
  if (!documents.value.some((item) => item.status === 'processing')) return
  timer = window.setInterval(async () => {
    try {
      await refresh()
      if (!documents.value.some((item) => item.status === 'processing')) stopPolling()
    } catch {
      stopPolling()
    }
  }, 2500)
}

function stopPolling() {
  if (timer) {
    window.clearInterval(timer)
    timer = undefined
  }
}

onMounted(async () => {
  try {
    await refresh()
    startPolling()
  } catch {
    ui.error('加载知识库失败', '请检查后端服务')
  } finally {
    loading.value = false
  }
})

onUnmounted(stopPolling)

async function uploadFiles(files: FileList | File[]) {
  const list = Array.from(files)
  if (!list.length || uploading.value) return
  uploading.value = true
  for (const file of list) {
    try {
      await kbApi.upload(file)
      ui.success('已开始解析', `${file.name} 正在切分与向量化`)
    } catch (error) {
      ui.error('上传失败', `${file.name}：${apiError(error)}`)
    }
  }
  uploading.value = false
  try {
    await refresh()
    startPolling()
  } catch {
    /* ignore */
  }
}

function onDrop(event: DragEvent) {
  dragOver.value = false
  if (event.dataTransfer?.files?.length) {
    uploadFiles(event.dataTransfer.files)
  }
}

function onPick(event: Event) {
  const target = event.target as HTMLInputElement
  if (target.files?.length) uploadFiles(target.files)
  target.value = ''
}

async function confirmDelete() {
  if (!deleteTarget.value) return
  deleting.value = true
  try {
    await kbApi.remove(deleteTarget.value.id)
    ui.success('文档已删除', '相关向量与片段已同步清理')
    deleteTarget.value = null
    await refresh()
  } catch (error) {
    ui.error('删除失败', apiError(error))
  } finally {
    deleting.value = false
  }
}

const statusMeta: Record<string, { label: string; class: string }> = {
  ready: { label: '已就绪', class: 'bg-emerald-50 text-emerald-600' },
  processing: { label: '处理中', class: 'bg-amber-50 text-amber-600' },
  failed: { label: '失败', class: 'bg-rose-50 text-rose-600' },
}
</script>

<template>
  <div class="h-full overflow-y-auto">
    <div class="mx-auto max-w-5xl px-5 py-6 lg:px-8">
      <header class="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 class="text-xl font-semibold tracking-tight text-ink-900">知识库</h1>
          <p class="mt-1 text-sm text-ink-500">
            上传课件、笔记或 PDF，知序会切分并写入 Qdrant，回答时自动引用出处。
          </p>
        </div>
        <button class="btn btn-primary" :disabled="uploading" @click="fileInput?.click()">
          <UploadCloud class="h-4 w-4" />
          {{ uploading ? '上传中…' : '上传资料' }}
        </button>
        <input
          ref="fileInput"
          type="file"
          class="hidden"
          accept=".pdf,.docx,.md,.markdown,.txt,.csv"
          multiple
          @change="onPick"
        />
      </header>

      <div class="mt-5 grid gap-3 sm:grid-cols-3">
        <div class="card flex items-center gap-3 p-4">
          <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
            <FileText class="h-4 w-4" />
          </span>
          <div>
            <p class="text-[11px] text-ink-400">文档</p>
            <p class="text-lg font-semibold tabular-nums text-ink-900">{{ stats?.documents ?? 0 }}</p>
          </div>
        </div>
        <div class="card flex items-center gap-3 p-4">
          <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
            <Layers class="h-4 w-4" />
          </span>
          <div>
            <p class="text-[11px] text-ink-400">向量片段</p>
            <p class="text-lg font-semibold tabular-nums text-ink-900">{{ stats?.chunks ?? 0 }}</p>
          </div>
        </div>
        <div class="card flex items-center gap-3 p-4">
          <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
            <Type class="h-4 w-4" />
          </span>
          <div>
            <p class="text-[11px] text-ink-400">解析字符</p>
            <p class="text-lg font-semibold tabular-nums text-ink-900">
              {{ (stats?.chars ?? 0).toLocaleString() }}
            </p>
          </div>
        </div>
      </div>

      <div
        v-if="stats?.embedding_degraded"
        class="mt-3 flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[12px] text-amber-800"
      >
        <AlertCircle class="h-4 w-4 shrink-0" />
        向量服务当前不可用，已启用本地哈希向量兜底，检索精度会下降。恢复后重新上传即可。
      </div>

      <!-- 上传区 -->
      <div
        class="mt-5 cursor-pointer rounded-2xl border-2 border-dashed bg-white/60 px-6 py-8 text-center transition"
        :class="dragOver ? 'border-brand-400 bg-brand-50/60' : 'border-ink-200 hover:border-brand-300 hover:bg-white'"
        @click="fileInput?.click()"
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop"
      >
        <div class="mx-auto flex h-11 w-11 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
          <Loader2 v-if="uploading" class="h-5 w-5 animate-spin" />
          <UploadCloud v-else class="h-5 w-5" />
        </div>
        <p class="mt-3 text-sm font-medium text-ink-800">
          {{ uploading ? '正在上传…' : '拖拽文件到这里，或点击选择' }}
        </p>
        <p class="mt-1 text-[11px] text-ink-400">支持 PDF / Word(.docx) / Markdown / TXT / CSV，单个文件不超过 20MB</p>
      </div>

      <!-- 文档列表 -->
      <section class="mt-6">
        <div class="mb-2.5 flex items-center justify-between">
          <h2 class="text-sm font-semibold text-ink-800">我的资料</h2>
          <span v-if="processing" class="inline-flex items-center gap-1.5 text-[11px] text-amber-600">
            <Loader2 class="h-3 w-3 animate-spin" />
            {{ processing }} 个文件正在处理
          </span>
        </div>

        <div v-if="loading" class="card px-4 py-10 text-center text-[12px] text-ink-400">加载中…</div>

        <div v-else-if="documents.length" class="space-y-2">
          <div
            v-for="doc in documents"
            :key="doc.id"
            class="card group flex items-center gap-3 px-4 py-3 transition hover:border-brand-200"
          >
            <span
              class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
              :class="doc.status === 'failed' ? 'bg-rose-50 text-rose-500' : 'bg-brand-50 text-brand-600'"
            >
              <FileText class="h-4 w-4" />
            </span>

            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <p class="truncate text-[13px] font-medium text-ink-800">{{ doc.original_name }}</p>
                <span class="chip" :class="statusMeta[doc.status]?.class">
                  <Loader2 v-if="doc.status === 'processing'" class="h-3 w-3 animate-spin" />
                  <CheckCircle2 v-else-if="doc.status === 'ready'" class="h-3 w-3" />
                  <AlertCircle v-else class="h-3 w-3" />
                  {{ statusMeta[doc.status]?.label || doc.status }}
                </span>
              </div>
              <p class="mt-1 text-[11px] text-ink-400">
                {{ formatBytes(doc.size_bytes) }} ·
                {{ doc.status === 'ready' ? `${doc.chunk_count} 个片段` : doc.status === 'failed' ? '处理失败' : '正在解析' }}
                · {{ formatDate(doc.created_at) }}
              </p>
              <p v-if="doc.status === 'failed' && doc.error" class="mt-1 text-[11px] text-rose-500">
                {{ doc.error }}
              </p>
            </div>

            <button
              class="rounded-lg p-2 text-ink-300 opacity-0 transition hover:bg-rose-50 hover:text-rose-500 group-hover:opacity-100"
              title="删除文档"
              @click="deleteTarget = doc"
            >
              <Trash2 class="h-4 w-4" />
            </button>
          </div>
        </div>

        <EmptyState
          v-else
          title="还没有上传任何资料"
          description="上传课程课件或课堂笔记，知序就能基于你的材料回答，并标注具体页码。"
        >
          <template #icon><Database class="h-6 w-6" /></template>
          <template #action>
            <button class="btn btn-primary" @click="fileInput?.click()">
              <UploadCloud class="h-4 w-4" />
              上传第一份资料
            </button>
          </template>
        </EmptyState>
      </section>
    </div>

    <ConfirmDialog
      :open="deleteTarget !== null"
      title="删除这份资料？"
      :description="`《${deleteTarget?.original_name || ''}》的原文、切分片段与 Qdrant 向量都会被删除，引用将不再包含它。`"
      confirm-text="删除"
      danger
      :loading="deleting"
      @cancel="deleteTarget = null"
      @confirm="confirmDelete"
    />
  </div>
</template>
