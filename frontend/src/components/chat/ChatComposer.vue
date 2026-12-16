<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ArrowUp, Sparkles, Square } from 'lucide-vue-next'

const props = withDefaults(defineProps<{ streaming: boolean; disabled?: boolean }>(), {
  disabled: false,
})
const emit = defineEmits<{ send: [value: string]; stop: [] }>()

const text = ref('')
const el = ref<HTMLTextAreaElement | null>(null)
const focused = ref(false)

const canSend = computed(() => text.value.trim().length > 0 && !props.streaming && !props.disabled)

function resize() {
  if (!el.value) return
  el.value.style.height = 'auto'
  el.value.style.height = `${Math.min(el.value.scrollHeight, 200)}px`
}

function submit() {
  const value = text.value.trim()
  if (!value || props.streaming || props.disabled) return
  emit('send', value)
  text.value = ''
  nextTick(resize)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}

watch(
  () => props.streaming,
  () => nextTick(resize),
)

defineExpose({ focus: () => el.value?.focus() })
</script>

<template>
  <div
    class="rounded-2xl border bg-white p-2.5 shadow-soft transition"
    :class="focused ? 'border-brand-300 ring-4 ring-brand-500/10' : 'border-ink-200'"
  >
    <textarea
      ref="el"
      v-model="text"
      rows="1"
      class="max-h-[200px] w-full resize-none border-0 bg-transparent px-2 py-1.5 text-[14px] leading-6 text-ink-900 outline-none placeholder:text-ink-400"
      placeholder="描述你的学习目标，或直接提问。例如：用我的笔记出 5 道线性代数题"
      :disabled="disabled"
      @input="resize"
      @keydown="onKeydown"
      @focus="focused = true"
      @blur="focused = false"
    ></textarea>

    <div class="flex items-center justify-between px-1 pt-1">
      <div class="flex items-center gap-2 text-[11px] text-ink-400">
        <span class="inline-flex items-center gap-1 rounded-md bg-ink-50 px-1.5 py-0.5">
          <Sparkles class="h-3 w-3 text-brand-400" />
          DeepSeek
        </span>
        <span class="hidden sm:inline">Enter 发送 · Shift + Enter 换行</span>
      </div>

      <div class="flex items-center gap-2">
        <span v-if="text.length > 600" class="text-[11px] tabular-nums text-ink-400">{{ text.length }}/8000</span>
        <button
          v-if="streaming"
          class="flex h-9 w-9 items-center justify-center rounded-xl bg-ink-900 text-white transition hover:bg-ink-800"
          title="停止生成"
          @click="emit('stop')"
        >
          <Square class="h-3.5 w-3.5 fill-current" />
        </button>
        <button
          v-else
          class="flex h-9 w-9 items-center justify-center rounded-xl text-white transition"
          :class="canSend ? 'bg-gradient-to-b from-brand-500 to-brand-600 shadow-[0_6px_16px_-8px_rgba(90,91,221,.9)] hover:to-brand-700' : 'bg-ink-300'"
          :disabled="!canSend"
          title="发送"
          @click="submit"
        >
          <ArrowUp class="h-4 w-4" />
        </button>
      </div>
    </div>
  </div>
</template>
