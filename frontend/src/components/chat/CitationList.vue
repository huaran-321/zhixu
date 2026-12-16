<script setup lang="ts">
import { ref } from 'vue'
import { BookOpen, ChevronRight } from 'lucide-vue-next'
import type { Citation } from '@/types'

defineProps<{ citations: Citation[] }>()

const active = ref<number | null>(null)

function toggle(ref_: number) {
  active.value = active.value === ref_ ? null : ref_
}
</script>

<template>
  <div v-if="citations.length" class="mt-3">
    <div class="flex flex-wrap items-center gap-1.5">
      <span class="mr-1 inline-flex items-center gap-1 text-[11px] font-medium text-ink-400">
        <BookOpen class="h-3 w-3" />
        引用来源
      </span>
      <button
        v-for="item in citations"
        :key="item.ref"
        class="inline-flex max-w-[220px] items-center gap-1 rounded-lg border px-2 py-1 text-[11px] transition"
        :class="
          active === item.ref
            ? 'border-brand-300 bg-brand-50 text-brand-700'
            : 'border-ink-200 bg-white text-ink-500 hover:border-brand-200 hover:text-brand-600'
        "
        @click="toggle(item.ref)"
      >
        <span class="font-semibold">[{{ item.ref }}]</span>
        <span class="truncate">{{ item.source }}</span>
        <span v-if="item.page" class="shrink-0 text-ink-400">p.{{ item.page }}</span>
        <ChevronRight class="h-3 w-3 shrink-0 transition" :class="{ 'rotate-90': active === item.ref }" />
      </button>
    </div>

    <div v-if="active !== null" class="mt-2 animate-fade-in rounded-xl border border-brand-100 bg-brand-50/50 p-3">
      <p v-for="item in citations.filter((c) => c.ref === active)" :key="item.ref" class="text-[12px] leading-6 text-ink-600">
        {{ item.snippet }}
      </p>
    </div>
  </div>
</template>
