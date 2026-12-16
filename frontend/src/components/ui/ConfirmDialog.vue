<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next'

withDefaults(
  defineProps<{
    open: boolean
    title?: string
    description?: string
    confirmText?: string
    cancelText?: string
    danger?: boolean
    loading?: boolean
  }>(),
  {
    title: '确认操作',
    description: '',
    confirmText: '确认',
    cancelText: '取消',
    danger: false,
    loading: false,
  },
)

const emit = defineEmits<{ confirm: []; cancel: [] }>()
</script>

<template>
  <teleport to="body">
    <transition name="fade">
      <div
        v-if="open"
        class="fixed inset-0 z-[90] flex items-center justify-center bg-ink-900/30 p-4 backdrop-blur-sm"
        @click.self="emit('cancel')"
      >
        <div class="w-full max-w-sm rounded-2xl border border-white/60 bg-white p-6 shadow-lift animate-fade-up">
          <div class="flex items-start gap-3">
            <div
              class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
              :class="danger ? 'bg-rose-50 text-rose-500' : 'bg-brand-50 text-brand-600'"
            >
              <AlertTriangle class="h-5 w-5" />
            </div>
            <div class="min-w-0">
              <h3 class="text-base font-semibold text-ink-900">{{ title }}</h3>
              <p v-if="description" class="mt-1 text-sm leading-6 text-ink-500">{{ description }}</p>
            </div>
          </div>
          <div class="mt-6 flex justify-end gap-2">
            <button class="btn btn-secondary" :disabled="loading" @click="emit('cancel')">
              {{ cancelText }}
            </button>
            <button
              class="btn"
              :class="danger ? 'bg-rose-500 text-white hover:bg-rose-600' : 'btn-primary'"
              :disabled="loading"
              @click="emit('confirm')"
            >
              {{ loading ? '处理中…' : confirmText }}
            </button>
          </div>
        </div>
      </div>
    </transition>
  </teleport>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
