import { clearToken, getActiveStoreId, getToken } from './api'

export async function uploadFile(file: File): Promise<string> {
  const body = new FormData()
  body.append('file', file)
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const sid = getActiveStoreId()
  const path =
    sid != null ? `/api/admin/uploads?as_store_id=${encodeURIComponent(String(sid))}` : '/api/admin/uploads'
  const res = await fetch(path, { method: 'POST', headers, body })
  if (res.status === 401) {
    clearToken()
    window.location.href = '/admin/login'
  }
  const text = await res.text()
  const data = text ? (JSON.parse(text) as { detail?: string; url?: string }) : null
  if (!res.ok || !data?.url) {
    throw new Error(data?.detail || '上传失败')
  }
  return data.url
}
