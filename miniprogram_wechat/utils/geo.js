/** Haversine 距离（米）。坐标为 gcj02。 */
function distanceMeters(lat1, lng1, lat2, lng2) {
  const toRad = (d) => (d * Math.PI) / 180
  const R = 6371000
  const dLat = toRad(lat2 - lat1)
  const dLng = toRad(lng2 - lng1)
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) * Math.sin(dLng / 2)
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

function formatDistance(m) {
  if (m == null || !isFinite(m) || m < 0) return ''
  if (m < 1000) return Math.round(m) + ' m'
  return (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km'
}

function hasCoord(lat, lng) {
  const a = Number(lat)
  const b = Number(lng)
  return isFinite(a) && isFinite(b) && (Math.abs(a) > 1e-6 || Math.abs(b) > 1e-6)
}

function openLocation(opts) {
  const latitude = Number(opts.latitude)
  const longitude = Number(opts.longitude)
  if (!hasCoord(latitude, longitude)) {
    wx.showToast({ title: '未配置坐标', icon: 'none' })
    return
  }
  wx.openLocation({
    latitude,
    longitude,
    scale: opts.scale || 16,
    name: opts.name || '',
    address: opts.address || ''
  })
}

/**
 * 取当前位置（gcj02）。失败返回 null，不打断页面。
 */
function getUserLocation() {
  return new Promise((resolve) => {
    wx.getLocation({
      type: 'gcj02',
      isHighAccuracy: true,
      success: (res) => {
        resolve({ latitude: res.latitude, longitude: res.longitude })
      },
      fail: () => resolve(null)
    })
  })
}

/** 按与用户距离排序；无坐标的排后面；无定位则保持原序。 */
function sortByDistance(items, userLoc) {
  if (!userLoc || !hasCoord(userLoc.latitude, userLoc.longitude)) {
    return items.map((it) => ({ ...it, distanceM: null, distanceLabel: '' }))
  }
  const enriched = items.map((it) => {
    if (!hasCoord(it.latitude, it.longitude)) {
      return { ...it, distanceM: null, distanceLabel: '' }
    }
    const m = distanceMeters(userLoc.latitude, userLoc.longitude, Number(it.latitude), Number(it.longitude))
    return { ...it, distanceM: m, distanceLabel: formatDistance(m) }
  })
  enriched.sort((a, b) => {
    if (a.distanceM == null && b.distanceM == null) return 0
    if (a.distanceM == null) return 1
    if (b.distanceM == null) return -1
    return a.distanceM - b.distanceM
  })
  return enriched
}

module.exports = {
  distanceMeters,
  formatDistance,
  hasCoord,
  openLocation,
  getUserLocation,
  sortByDistance
}
