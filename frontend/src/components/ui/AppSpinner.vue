<script setup lang="ts">
import { Loader2 } from 'lucide-vue-next'

withDefaults(defineProps<{ size?: number; label?: string }>(), { size: 18, label: '' })
</script>

<template>
  <span class="inline-flex items-center gap-2 text-ink-500">
    <Loader2 class="animate-spin" :style="{ width: `${size}px`, height: `${size}px` }" />
    <span v-if="label" class="text-xs">{{ label }}</span>
  </span>
</template>
