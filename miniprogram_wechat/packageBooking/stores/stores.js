const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const storeCtx = require('../../utils/store_ctx')
const geo = require('../../utils/geo')
const app = getApp()

Page({
  data: { stores: [], qrUrl: '', locHint: '', selectedId: 0 },
  _rawStores: [],
  onShow() {
    const sel = storeCtx.getSelectedCached()
    const selectedId = storeCtx.getSelectedId()
    if (sel && sel.service_qr_url) {
      this.setData({ qrUrl: bridge.mediaUrl(sel.service_qr_url), selectedId })
    } else {
      this.setData({ selectedId })
    }
    const cached = cache.pubGet('stores')
    if (cached && cached.data && cached.data.items) {
      this._rawStores = cached.data.items
      this._paintList(cached.data.items)
    }
    bridge.listStores(
      (data) => {
        const items = (data && data.items) || []
        cache.pubSet('stores', { items }, Date.now() + storeCtx.STORES_TTL)
        this._rawStores = items
        this._paintList(items)
        const cur = items.find((s) => s.id === storeCtx.getSelectedId()) || items[0]
        if (cur) {
          this.setData({ qrUrl: bridge.mediaUrl(cur.service_qr_url || '') })
        }
      },
      () => {}
    )
  },
  _paintList(items) {
    const sid = storeCtx.getSelectedId()
    const marked = (items || []).map((s) => ({
      ...s,
      current: sid ? s.id === sid : !!s.current
    }))
    this.setData({ stores: marked, selectedId: sid })
    this._applyLocation(marked)
  },
  async _applyLocation(items) {
    this.setData({ locHint: '定位中…' })
    const loc = await geo.getUserLocation()
    if (!loc) {
      this.setData({
        stores: items,
        locHint: items.length > 1 ? '未获取到定位' : ''
      })
      return
    }
    const sorted = geo.sortByDistance(items, loc)
    this.setData({
      stores: sorted,
      locHint: items.length > 1 ? '已按距离排序' : ''
    })
  },
  onSelect(e) {
    const id = Number(e.currentTarget.dataset.id)
    const item = (this.data.stores || []).find((s) => s.id === id) || this._rawStores.find((s) => s.id === id)
    if (!item) return
    const prev = storeCtx.getSelectedId()
    storeCtx.setSelected(item)
    this.setData({
      selectedId: item.id,
      qrUrl: bridge.mediaUrl(item.service_qr_url || ''),
      stores: (this.data.stores || []).map((s) => ({ ...s, current: s.id === item.id }))
    })
    if (prev !== item.id) {
      const uid = (app.globalData.userProfile && app.globalData.userProfile.id) || 0
      storeCtx.clearOpenPermitOnSwitch(uid)
      // 预取新店
      bridge.siteFeatures(
        (f) => cache.pubSet(storeCtx.storeKey(item.id, 'features'), f, Date.now() + 60 * 1000),
        () => {}
      )
      bridge.doorStatus(
        (room) => cache.pubSet(storeCtx.storeKey(item.id, 'doorStatus'), room),
        () => {}
      )
    }
    wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/index/index' }) })
  },
  onOpenMap(e) {
    const id = Number(e.currentTarget.dataset.id)
    const item = (this.data.stores || []).find((s) => s.id === id)
    if (!item) return
    geo.openLocation({
      latitude: item.latitude,
      longitude: item.longitude,
      name: item.name || '门店',
      address: item.address || ''
    })
  },
  onSaveQr() {
    const url = this.data.qrUrl
    if (!url) return
    wx.downloadFile({
      url,
      success: (res) => {
        if (res.statusCode !== 200) {
          wx.showToast({ title: '下载失败', icon: 'none' })
          return
        }
        wx.saveImageToPhotosAlbum({
          filePath: res.tempFilePath,
          success: () => wx.showToast({ title: '已保存' }),
          fail: () => wx.showToast({ title: '请授权相册', icon: 'none' })
        })
      },
      fail: () => wx.showToast({ title: '下载失败', icon: 'none' })
    })
  }
})
