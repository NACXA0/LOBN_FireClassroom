/**
 * 本地缓存：pub:* 人人可看；u:{userId}:* 仅当前用户。
 *
 * 可缓存（展示 / 弱网先读）：门状态、老师看板、预约策略、教室名、
 * 用户资料/余额、开门许可（必须带 exp=window_end）。
 *
 * 禁止：人脸文件、门禁地址、开门请求体、grant 密钥、订阅授权结果。
 * 真正开门仍每次 POST；许可缓存只帮弱网「先看着 / 先点再刷」。
 */
const CACHE_V = 2

/** 开门许可建议后台刷新间隔（秒）；未过期仍可先用 */
const OPEN_PERMIT_SOFT_TTL = 45
/** 展示类 pub 数据软过期（秒） */
const PUB_SOFT_TTL = 30

function _wrap(data, expiresAt) {
  const row = { v: CACHE_V, ts: Date.now(), data: data }
  if (expiresAt != null && Number(expiresAt) > 0) {
    row.exp = Number(expiresAt)
  }
  return row
}

function _unwrap(raw) {
  if (!raw || typeof raw !== 'object' || raw.v !== CACHE_V) return null
  if (raw.exp != null && Date.now() > Number(raw.exp)) return null
  return raw
}

function pubGet(key) {
  try {
    return _unwrap(wx.getStorageSync('pub:' + key))
  } catch (e) {
    return null
  }
}

function pubSet(key, data, expiresAt) {
  try {
    wx.setStorageSync('pub:' + key, _wrap(data, expiresAt))
  } catch (e) {}
}

function userKey(userId, key) {
  return 'u:' + String(userId || 0) + ':' + key
}

function userGet(userId, key) {
  if (!userId) return null
  try {
    return _unwrap(wx.getStorageSync(userKey(userId, key)))
  } catch (e) {
    return null
  }
}

function userSet(userId, key, data, expiresAt) {
  if (!userId) return
  try {
    wx.setStorageSync(userKey(userId, key), _wrap(data, expiresAt))
  } catch (e) {}
}

function clearUserCaches() {
  try {
    const info = wx.getStorageInfoSync()
    const keys = (info && info.keys) || []
    keys.forEach((k) => {
      if (k.indexOf('u:') === 0) {
        try {
          wx.removeStorageSync(k)
        } catch (e) {}
      }
    })
  } catch (e) {}
}

function ageSec(entry) {
  if (!entry || !entry.ts) return 99999
  return Math.max(0, Math.floor((Date.now() - entry.ts) / 1000))
}

/** 未硬过期，但已超过软 TTL → 先画缓存并后台刷新 */
function isSoftStale(entry, softTtlSec) {
  if (!entry) return true
  return ageSec(entry) > (softTtlSec == null ? PUB_SOFT_TTL : softTtlSec)
}

/**
 * 写入开门许可：有效期对齐服务端 window_end（秒时间戳）。
 * 无 window_end 时最多缓存 120 秒。
 */
function setOpenPermit(userId, permit) {
  if (!userId || !permit) return
  const endSec = Number(permit.window_end || 0)
  const expMs = endSec > 0 ? endSec * 1000 : Date.now() + 120 * 1000
  userSet(userId, 'openPermit', {
    allowed: !!permit.allowed,
    grant_id: permit.grant_id || null,
    window_start: permit.window_start || null,
    window_end: permit.window_end || null
  }, expMs)
}

function getOpenPermit(userId) {
  const entry = userGet(userId, 'openPermit')
  if (!entry || !entry.data) return null
  const data = entry.data
  if (!data.allowed) return { entry, data, softStale: isSoftStale(entry, OPEN_PERMIT_SOFT_TTL) }
  const endSec = Number(data.window_end || 0)
  if (endSec > 0 && Date.now() / 1000 > endSec) return null
  return { entry, data, softStale: isSoftStale(entry, OPEN_PERMIT_SOFT_TTL) }
}

module.exports = {
  pubGet,
  pubSet,
  userGet,
  userSet,
  clearUserCaches,
  ageSec,
  isSoftStale,
  setOpenPermit,
  getOpenPermit,
  PUB_SOFT_TTL,
  OPEN_PERMIT_SOFT_TTL
}
