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
export async function api(path, method = 'GET', body, retry = true, csrfToken = csrf(), asBlob = false) {
  const multipart = body instanceof FormData
  const response = await fetch('/api' + path, { method, credentials: 'include', headers: {
    ...(multipart ? {} : { 'Content-Type': 'application/json' }), 'X-CSRF-Token': csrfToken, ...(auth.token ? { Authorization: `Bearer ${auth.token}` } : {})
  }, ...(body !== undefined ? { body: multipart ? body : JSON.stringify(body) } : {}) })
  if (response.status === 401 && retry && !path.startsWith('/auth/')) {
    await restore()
    if (auth.token) return api(path, method, body, false, csrf(), asBlob)
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    const error = new Error(typeof data.detail === 'string' ? data.detail : Array.isArray(data.detail) ? data.detail.map(item => item.msg).join('. ') : data.detail?.message || 'Revisa los datos del formulario')
    error.details = data.detail
    error.status = response.status
    error.retryAfter = Number(response.headers.get('Retry-After'))
    throw error
  }
  if (response.status === 204) return null
  return asBlob ? response.blob() : response.json()
}
export function apiBlob(path) { return api(path, 'GET', undefined, true, undefined, true) }
export const loginChallenge = reactive({ pending: null })
export async function startLogin(body) {
  loginChallenge.pending = await api('/auth/login', 'POST', body)
}
export async function verifyLogin(code, workshopChoice) {
  const data = await api('/auth/login/verify', 'POST', {
    challenge: loginChallenge.pending.challenge, code, ...(workshopChoice ? { workshop_choice: workshopChoice } : {})
  })
  loginChallenge.pending = null
  auth.token = data.access_token
  auth.user = data.user
}
export async function cancelLogin() {
  const challenge = loginChallenge.pending?.challenge
  loginChallenge.pending = null
  if (challenge) {
    try { await api('/auth/login/cancel', 'POST', { challenge }) }
    catch { /* The server also expires abandoned challenges. */ }
  }
}
export async function registerAccount(body, workshop = false) {
  const { csrf_token } = await api('/auth/register/csrf')
  return api(workshop ? '/auth/register/workshop' : '/auth/register', 'POST', body, false, csrf_token)
}
export async function logout() { await api('/auth/logout', 'POST'); auth.token = ''; auth.user = null }
export function clearAuth() { auth.token = ''; auth.user = null }

export function authErrorMessage(error) {
  if (error.status !== 429) return error.message
  const seconds = error.retryAfter
  if (!Number.isSafeInteger(seconds) || seconds < 1) return 'Demasiados intentos. Intenta más tarde.'
  const count = seconds < 60 ? seconds : Math.ceil(seconds / 60)
  const unit = seconds < 60 ? 'segundo' : 'minuto'
  return `Demasiados intentos. Vuelve a intentarlo en ${count} ${unit}${count === 1 ? '' : 's'}.`
}
