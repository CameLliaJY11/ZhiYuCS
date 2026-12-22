const BASE = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '')

let accessToken = ''
let unauthorizedHandler = null

export function setAccessToken(token) {
  accessToken = token || ''
}

export function onUnauthorized(handler) {
  unauthorizedHandler = typeof handler === 'function' ? handler : null
}

export class ApiError extends Error {
  constructor(message, status = 0, payload = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
  }
}

export function qs(params = {}) {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.set(key, value)
  })
  const text = search.toString()
  return text ? `?${text}` : ''
}

export async function api(path, options = {}) {
  const { method = 'GET', body, headers, signal } = options
  const init = {
    method,
    signal,
    headers: { Accept: 'application/json', ...(headers || {}) },
  }
  if (accessToken) init.headers.Authorization = `Bearer ${accessToken}`
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(body)
  }

  let response
  try {
    response = await fetch(`${BASE}${path}`, init)
  } catch (error) {
    if (error?.name === 'AbortError') throw error
    throw new ApiError('无法连接到后端服务，请确认 uvicorn 已启动。')
  }

  const contentType = response.headers.get('content-type') || ''
  let data = null
  if (contentType.includes('application/json')) {
    data = await response.json().catch(() => null)
  } else {
    data = await response.text().catch(() => '')
  }

  if (!response.ok) {
    const detail = data && typeof data === 'object' ? data.detail : null
    let message = ''
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail)) message = detail.map((item) => item.msg || '').filter(Boolean).join('；')
    else if (detail && typeof detail === 'object') message = detail.message || JSON.stringify(detail)
    else if (typeof data === 'string' && data) message = data

    if (
      response.status === 401 &&
      !path.startsWith('/auth/login') &&
      !path.startsWith('/auth/logout') &&
      unauthorizedHandler
    ) {
      unauthorizedHandler(data)
    }
    throw new ApiError(message || `请求失败（${response.status}）`, response.status, data)
  }
  return data
}

export const get = (path, signal) => api(path, { signal })
export const post = (path, body) => api(path, { method: 'POST', body })
export const patch = (path, body) => api(path, { method: 'PATCH', body })
