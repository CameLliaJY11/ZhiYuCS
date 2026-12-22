import { reactive } from 'vue'

export const toastState = reactive({
  visible: false,
  message: '',
  type: 'success',
  id: 0,
})

let timer = null

export function toast(message, type = 'success', duration = 3600) {
  if (!message) return
  if (timer) clearTimeout(timer)
  toastState.message = String(message)
  toastState.type = type
  toastState.id += 1
  toastState.visible = true
  timer = setTimeout(() => {
    toastState.visible = false
  }, duration)
}

export function dismissToast() {
  if (timer) clearTimeout(timer)
  toastState.visible = false
}
