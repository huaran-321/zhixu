<script setup lang="ts">
import { Inbox } from 'lucide-vue-next'

withDefaults(
  defineProps<{ title?: string; description?: string; compact?: boolean }>(),
  { title: '这里还是空的', description: '', compact: false },
)
</script>

<template>
  <div
    class="flex flex-col items-center justify-center rounded-2xl border border-dashed border-ink-200 bg-white/60 text-center"
    :class="compact ? 'px-4 py-8' : 'px-6 py-16'"
  >
    <div class="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-500">
      <slot name="icon"><Inbox class="h-6 w-6" /></slot>
    </div>
    <h3 class="mt-4 text-sm font-semibold text-ink-800">{{ title }}</h3>
    <p v-if="description" class="mt-1 max-w-sm text-xs leading-5 text-ink-500">{{ description }}</p>
    <div class="mt-4">
      <slot name="action" />
    </div>
  </div>
</template>
