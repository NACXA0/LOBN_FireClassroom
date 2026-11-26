const TOKEN_KEY = 'lobn_staff_token'
const ACTIVE_STORE_KEY = 'lobn_active_store_id'

const STORE_SCOPE_EXACT = new Set([
  '/api/admin/auth-mode',
  '/api/admin/login',
  '/api/admin/wx-login',
])

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function getActiveStoreId(): number | null {
  const raw = sessionStorage.getItem(ACTIVE_STORE_KEY)
  if (!raw) return null
  const id = Number(raw)
  if (!Number.isInteger(id) || id <= 0) return null
  return id
}

export function setActiveStoreId(id: number | null) {
  if (id == null) sessionStorage.removeItem(ACTIVE_STORE_KEY)
  else sessionStorage.setItem(ACTIVE_STORE_KEY, String(id))
}

export class ApiError extends Error {
  status: number
  constructor(status: number, detail: string) {
    super(detail)
    this.status = status
    this.name = 'ApiError'
  }
}

function pathnameOf(path: string) {
  const q = path.indexOf('?')
  return q === -1 ? path : path.slice(0, q)
}

function skipsStoreScope(pathname: string) {
  if (STORE_SCOPE_EXACT.has(pathname)) return true
  return pathname === '/api/admin/login-ticket' || pathname.startsWith('/api/admin/login-ticket/')
}

function withActiveStore(path: string) {
  const pathname = pathnameOf(path)
  if (!pathname.startsWith('/api/admin') || skipsStoreScope(pathname)) return path
  const sid = getActiveStoreId()
  if (sid == null) return path
  const q = path.indexOf('?')
  const base = q === -1 ? path : path.slice(0, q)
  const params = new URLSearchParams(q === -1 ? '' : path.slice(q + 1))
  if (!params.has('as_store_id')) params.set('as_store_id', String(sid))
  const qs = params.toString()
  return qs ? `${base}?${qs}` : base
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json')
  }
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const res = await fetch(withActiveStore(path), { ...init, headers, signal: init.signal })
  if (res.status === 401) {
    clearToken()
    if (!path.includes('/login')) {
      window.location.href = '/admin/login'
    }
  }
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    throw new ApiError(res.status, data?.detail || res.statusText)
  }
  return data as T
}
