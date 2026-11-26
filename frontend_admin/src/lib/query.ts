import { api, getActiveStoreId } from './api'

type CacheEntry = { data: unknown }

const cache = new Map<string, CacheEntry>()
const inflight = new Map<string, Promise<unknown>>()
let epoch = 0

function cacheKey(path: string) {
  const sid = getActiveStoreId()
  return `${sid ?? ''}|${path}`
}

function pathOf(key: string) {
  const i = key.indexOf('|')
  return i === -1 ? key : key.slice(i + 1)
}

export function invalidatePrefix(prefix: string) {
  for (const key of cache.keys()) {
    if (pathOf(key).startsWith(prefix)) cache.delete(key)
  }
  for (const key of inflight.keys()) {
    if (pathOf(key).startsWith(prefix)) inflight.delete(key)
  }
}

export function clear() {
  epoch += 1
  cache.clear()
  inflight.clear()
}

export function cachedGet<T>(path: string, opts?: { force?: boolean; signal?: AbortSignal }): Promise<T> {
  const key = cacheKey(path)
  const share = !opts?.force && !opts?.signal
  if (share) {
    const hit = cache.get(key)
    if (hit) return Promise.resolve(hit.data as T)
    const pending = inflight.get(key)
    if (pending) return pending as Promise<T>
  }

  const seen = epoch
  const request = api<T>(path, { signal: opts?.signal }).then((data) => {
    if (seen === epoch && !opts?.signal?.aborted) cache.set(key, { data })
    return data
  })

  if (share) {
    inflight.set(key, request)
    void request.finally(() => {
      if (inflight.get(key) === request) inflight.delete(key)
    })
  }
  return request
}
