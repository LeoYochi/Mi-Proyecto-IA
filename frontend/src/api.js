import { reactive } from 'vue'
export const auth = reactive({ user: null, token: '', ready: false })
let refreshing
const csrf = () => decodeURIComponent(document.cookie.split('; ').find(x => x.startsWith('csrf='))?.split('=').slice(1).join('=') || '')
export async function restore() {
  if (!refreshing) refreshing = fetch('/api/auth/refresh', { method: 'POST', credentials: 'include', headers: { 'X-CSRF-Token': csrf() } })
    .then(async r => { if (!r.ok) throw Error('Inicia sesión'); const data = await r.json(); auth.token = data.access_token; auth.user = data.user })
    .catch(() => { auth.token = ''; auth.user = null })
    .finally(() => { auth.ready = true; refreshing = null })
  return refreshing
}
export async function api(path, method = 'GET', body, retry = true, csrfToken = csrf()) {
  const multipart = body instanceof FormData
  const response = await fetch('/api' + path, { method, credentials: 'include', headers: {
    ...(multipart ? {} : { 'Content-Type': 'application/json' }), 'X-CSRF-Token': csrfToken, ...(auth.token ? { Authorization: `Bearer ${auth.token}` } : {})
  }, ...(body !== undefined ? { body: multipart ? body : JSON.stringify(body) } : {}) })
  if (response.status === 401 && retry && !path.startsWith('/auth/')) {
    await restore()
    if (auth.token) return api(path, method, body, false)
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const error = new Error(typeof data.detail === 'string' ? data.detail : Array.isArray(data.detail) ? data.detail.map(item => item.msg).join('. ') : data.detail?.message || 'Revisa los datos del formulario')
    error.details = data.detail
    error.status = response.status
    throw error
  }
  return response.status === 204 ? null : response.json()
}
export async function login(body) { const data = await api('/auth/login', 'POST', body); auth.token = data.access_token; auth.user = data.user }
export async function registerAccount(body, workshop = false) {
  const { csrf_token } = await api('/auth/register/csrf')
  return api(workshop ? '/auth/register/workshop' : '/auth/register', 'POST', body, false, csrf_token)
}
export async function logout() { await api('/auth/logout', 'POST'); auth.token = ''; auth.user = null }
export function clearAuth() { auth.token = ''; auth.user = null }
