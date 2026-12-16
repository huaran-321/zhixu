<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import renderMathInElement from 'katex/contrib/auto-render'
import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{ content: string }>()
const el = ref<HTMLElement | null>(null)
const html = computed(() => renderMarkdown(props.content))

function renderMath() {
  if (!el.value) return
  try {
    renderMathInElement(el.value, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false },
        { left: '\\(', right: '\\)', display: false },
        { left: '\\[', right: '\\]', display: true },
      ],
      throwOnError: false,
      ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
    })
  } catch {
    /* 公式渲染失败不影响正文 */
  }
}

watch(
  () => props.content,
  async () => {
    await nextTick()
    renderMath()
  },
)

onMounted(renderMath)
</script>

<template>
  <div ref="el" class="prose-chat" v-html="html"></div>
</template>
