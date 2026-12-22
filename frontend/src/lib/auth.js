import { reactive } from 'vue'
import { get, onUnauthorized, post, setAccessToken } from '../api'
import { toast } from './toast'

const STORAGE_KEY = 'zhiyu.auth.token'

export const authState = reactive({
  user: null,
  tenant: null,
  permissions: [],
  ready: false,
})

function readToken() {
  try {
    return window.localStorage.getItem(STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

function writeToken(token) {
  try {
    if (token) window.localStorage.setItem(STORAGE_KEY, token)
    else window.localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* storage can be unavailable in private contexts; the in-memory token still works */
  }
}

function applySession(payload) {
  authState.user = payload?.user || null
  authState.tenant = payload?.tenant || null
  authState.permissions = Array.isArray(payload?.permissions) ? payload.permissions : []
}

function clearSession() {
  setAccessToken('')
  writeToken('')
  authState.user = null
  authState.tenant = null
  authState.permissions = []
}

onUnauthorized(() => {
  const wasLoggedIn = Boolean(authState.user)
  clearSession()
  if (wasLoggedIn) toast('登录状态已失效，请重新登录', 'error')
})

export function hasPermission(permission) {
  return authState.permissions.includes(permission)
}

export function isAdmin() {
  return authState.user?.role === 'admin'
}

export async function hydrateAuth() {
  const token = readToken()
  if (!token) {
    authState.ready = true
    return null
  }
  setAccessToken(token)
  try {
    const data = await get('/auth/me')
    applySession(data)
    return data
  } catch {
    clearSession()
    return null
  } finally {
    authState.ready = true
  }
}

export async function login(email, password) {
  const data = await post('/auth/login', { email, password })
  if (!data?.access_token) throw new Error('登录响应异常，请稍后重试')
  writeToken(data.access_token)
  setAccessToken(data.access_token)
  applySession(data)
  authState.ready = true
  return data
}

export async function logout() {
  try {
    await post('/auth/logout', {})
  } catch {
    /* an expired or revoked token should still leave the browser session clean */
  }
  clearSession()
  authState.ready = true
}
