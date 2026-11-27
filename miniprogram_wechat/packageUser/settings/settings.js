const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const app = getApp()

Page({
  data: {
    showWifi: false,
    showRank: false
  },
  onShow() {
    const cached = cache.pubGet('features')
    if (cached && cached.data) this._apply(cached.data)
    bridge.siteFeatures(
      (f) => {
        cache.pubSet('features', f, Date.now() + 60 * 1000)
        this._apply(f)
      },
      () => {}
    )
  },
  _apply(f) {
    this.setData({
      showWifi: !!(f.wifi && f.wifi.show),
      showRank: !!f.rank_enabled
    })
  },
  goOrders() {
    wx.navigateTo({ url: '/packageUser/orders/orders' })
  },
  goShop() {
    wx.navigateTo({ url: '/packageShop/entitlement/entitlement' })
  },
  goMyOrders() {
    wx.navigateTo({ url: '/packageShop/myOrders/myOrders' })
  },
  goClaim() {
    wx.navigateTo({ url: '/packageShop/tuangou/tuangou' })
  },
  goWifi() {
    wx.navigateTo({ url: '/packageUser/wifi/wifi' })
  },
  goGuide() {
    wx.navigateTo({ url: '/packageUser/guide/guide' })
  },
  goFace() {
    wx.navigateTo({ url: '/packageUser/faceEnroll/faceEnroll' })
  },
  goRank() {
    wx.navigateTo({ url: '/packageUser/rank/rank' })
  },
  logout() {
    wx.showModal({
      title: '退出登录',
      content: '确定退出当前微信登录？',
      confirmText: '退出登录',
      success: (res) => {
        if (!res.confirm) return
        app.logoutLocal()
        wx.switchTab({ url: '/pages/user/user' })
      }
    })
  }
})
