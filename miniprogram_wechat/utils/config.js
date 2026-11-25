/**
 * 读取小程序 config.js；缺失时回落到 example 默认值。
 */
function load() {
  let raw = null
  try {
    raw = require('../config.js')
  } catch (e) {
    try {
      raw = require('../config.example.js')
    } catch (e2) {
      raw = {}
    }
  }
  const isProd = !!raw.is_prod
  const baseUrlProd = (raw.baseUrlProd || 'https://fireclassroom.aleedu.com').replace(/\/$/, '')
  const baseUrlDev = (raw.baseUrlDev || 'http://127.0.0.1:8900').replace(/\/$/, '')
  let baseUrl = isProd ? baseUrlProd : baseUrlDev
  const allowOverride = !isProd && raw.allowBaseUrlOverride !== false

  if (allowOverride) {
    try {
      const override = wx.getStorageSync('baseUrl')
      if (override) baseUrl = String(override).replace(/\/$/, '')
    } catch (e) {}
  }

  return {
    isProd,
    is_prod: isProd,
    appName: raw.appName || '消防教室',
    baseUrl,
    baseUrlProd,
    baseUrlDev,
    mediaPublicBase: (raw.mediaPublicBase || '').replace(/\/$/, ''),
    allowBaseUrlOverride: allowOverride
  }
}

module.exports = {
  load
}
