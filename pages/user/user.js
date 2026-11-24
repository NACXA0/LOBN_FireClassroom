const bridge = require('../api_bridge')
const app = getApp()

Page({
  data: {
    isLogin: false,
    nickname: '',
    faceStatus: '',
    balance: 0,
    frozen: 0
  },
  onShow() {
    this.setData({ isLogin: !!app.globalData.isLogin })
    if (!app.globalData.isLogin) return
    bridge.me(
      (u) => this.setData({ nickname: u.nickname || '学员', faceStatus: u.face_status }),
      () => {}
    )
    bridge.balance(
      (b) => this.setData({ balance: b.balance_minutes, frozen: b.frozen_minutes }),
      () => {}
    )
  },
  goLogin() {
    wx.navigateTo({ url: '/pages/login/login' })
  },
  goFace() {
    wx.navigateTo({ url: '/pages/faceEnroll/faceEnroll' })
  },
  goRecharge() {
    wx.navigateTo({ url: '/pages/recharge/recharge' })
  },
  goRedeem() {
    wx.navigateTo({ url: '/pages/tuangou/tuangou' })
  },
  logout() {
    app.globalData.accessToken = ''
    app.globalData.refreshToken = ''
    app.globalData.isLogin = false
    wx.removeStorageSync('accessToken')
    wx.removeStorageSync('refreshToken')
    this.setData({ isLogin: false, nickname: '', balance: 0, frozen: 0 })
  }
})
