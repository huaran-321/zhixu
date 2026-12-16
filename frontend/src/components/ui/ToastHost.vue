<script setup lang="ts">
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-vue-next'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()

const styles: Record<string, { wrap: string; icon: any }> = {
  success: { wrap: 'border-emerald-200 bg-emerald-50 text-emerald-800', icon: CheckCircle2 },
  error: { wrap: 'border-rose-200 bg-rose-50 text-rose-800', icon: XCircle },
  warning: { wrap: 'border-amber-200 bg-amber-50 text-amber-900', icon: AlertTriangle },
  info: { wrap: 'border-brand-200 bg-brand-50 text-brand-800', icon: Info },
}
</script>

<template>
  <div class="pointer-events-none fixed right-4 top-4 z-[100] flex w-[min(92vw,380px)] flex-col gap-2">
    <transition-group name="toast">
      <div
        v-for="toast in ui.toasts"
        :key="toast.id"
        class="pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 shadow-soft backdrop-blur"
        :class="styles[toast.type]?.wrap"
      >
        <component :is="styles[toast.type]?.icon" class="mt-0.5 h-4 w-4 shrink-0" />
        <div class="min-w-0 flex-1">
          <p class="text-sm font-medium leading-5">{{ toast.title }}</p>
          <p v-if="toast.message" class="mt-0.5 text-xs leading-5 opacity-80">{{ toast.message }}</p>
        </div>
        <button class="rounded p-0.5 opacity-60 transition hover:opacity-100" @click="ui.dismiss(toast.id)">
          <X class="h-3.5 w-3.5" />
        </button>
      </div>
    </transition-group>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.25s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateX(16px);
}
.toast-move {
  transition: transform 0.25s ease;
}
</style>
