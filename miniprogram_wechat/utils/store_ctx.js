const cache = require('./cache')

const KEY = 'selectedStoreId'
const STORES_TTL = 5 * 60 * 1000

function getSelectedId() {
  try {
    const n = Number(wx.getStorageSync(KEY) || 0)
    if (n > 0) return n
  } catch (e) {}
  const hit = cache.pubGet('selectedStore')
  if (hit && hit.data && hit.data.id) return Number(hit.data.id)
  return 0
}

function setSelected(store) {
  if (!store || !store.id) return
  try {
    wx.setStorageSync(KEY, store.id)
  } catch (e) {}
  cache.pubSet('selectedStore', store, Date.now() + STORES_TTL)
}

function getSelectedCached() {
  const hit = cache.pubGet('selectedStore')
  if (hit && hit.data) return hit.data
  return null
}

function storeKey(id, suffix) {
  return 'store:' + String(id || 0) + ':' + suffix
}

function clearOpenPermitOnSwitch(userId) {
  if (!userId) return
  try {
    wx.removeStorageSync('u:' + String(userId) + ':openPermit')
  } catch (e) {}
}

module.exports = {
  getSelectedId,
  setSelected,
  getSelectedCached,
  storeKey,
  clearOpenPermitOnSwitch,
  STORES_TTL
}
