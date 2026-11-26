import { api } from '@/lib/api'

export type PersonalTag = {
  id: number
  label: string
  color: string
  created_at?: number
}

export type TagSubject =
  | 'user'
  | 'teacher'
  | 'staff'
  | 'order'
  | 'product'
  | 'campaign'
  | 'invoice'
  | 'store'

export const TAG_COLORS = [
  '#1a6b5c',
  '#c45c26',
  '#3b5bdb',
  '#9c36b5',
  '#e67700',
  '#087f5b',
  '#c92a2a',
  '#495057',
]

export async function listPersonalTags() {
  const data = await api<{ items: PersonalTag[] }>('/api/admin/personal-tags')
  return data.items || []
}

export async function createPersonalTag(label: string, color: string) {
  return api<PersonalTag>('/api/admin/personal-tags', {
    method: 'POST',
    body: JSON.stringify({ label, color }),
  })
}

export async function deletePersonalTag(id: number) {
  await api(`/api/admin/personal-tags/${id}`, { method: 'DELETE' })
}

export async function getSubjectTags(subject: TagSubject, id: number) {
  const data = await api<{ items: PersonalTag[] }>(`/api/admin/personal-tags/links/${subject}/${id}`)
  return data.items || []
}

export async function setSubjectTags(subject: TagSubject, id: number, tagIds: number[]) {
  const data = await api<{ items: PersonalTag[] }>(`/api/admin/personal-tags/links/${subject}/${id}`, {
    method: 'PUT',
    body: JSON.stringify({ tag_ids: tagIds }),
  })
  return data.items || []
}

export async function batchSubjectTags(subject: TagSubject, ids: number[]) {
  if (!ids.length) return {} as Record<string, PersonalTag[]>
  const data = await api<{ map: Record<string, PersonalTag[]> }>(
    `/api/admin/personal-tags/links/${subject}/batch`,
    {
      method: 'POST',
      body: JSON.stringify({ ids }),
    },
  )
  return data.map || {}
}
