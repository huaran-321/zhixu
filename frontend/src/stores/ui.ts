import { ref } from 'vue'
import { defineStore } from 'pinia'

export interface Toast {
  id: number
  type: 'success' | 'error' | 'info' | 'warning'
  title: string
  message?: string
}

let seq = 0

export const useUiStore = defineStore('ui', () => {
  const toasts = ref<Toast[]>([])

  function dismiss(id: number) {
    toasts.value = toasts.value.filter((item) => item.id !== id)
  }

  function push(type: Toast['type'], title: string, message?: string) {
    const id = ++seq
    toasts.value.push({ id, type, title, message })
    window.setTimeout(() => dismiss(id), 4200)
  }

  const success = (title: string, message?: string) => push('success', title, message)
  const error = (title: string, message?: string) => push('error', title, message)
  const info = (title: string, message?: string) => push('info', title, message)
  const warning = (title: string, message?: string) => push('warning', title, message)

  return { toasts, push, dismiss, success, error, info, warning }
})
