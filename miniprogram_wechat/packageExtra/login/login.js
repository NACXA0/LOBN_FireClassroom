/**
 * 微信登录：仅 wx.login → code → 云端换 JWT。
 * 进入页可静默一次；失败留在本页，给「再试一次」。
 */
const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: {
    appName: '消防教室',
    busy: false,
    btnLabel: '微信登录',
    error: ''
  },
  onLoad() {
    this.setData({ appName: app.globalData.appName || '消防教室' })
  },
  onShow() {
    if (app.globalData.isLogin) {
      this._leave()
      return
    }
    this.doLogin(true)
  },
  onTapLogin() {
    this.doLogin(false)
  },
  doLogin(silent) {
    if (this.data.busy) return
    this.setData({ busy: true, error: '' })
    bridge.loginWithWxCode(
      () => {
        this.setData({ busy: false, btnLabel: '微信登录', error: '' })
        if (!silent) wx.showToast({ title: '登录成功' })
        this._leave()
      },
      (err) => {
        this.setData({
          busy: false,
          btnLabel: '再试一次',
          error: silent ? '' : (err && err.detail) || '登录失败'
        })
      }
    )
  },
  _leave() {
    setTimeout(() => {
      wx.navigateBack({
        fail: () => wx.switchTab({ url: '/pages/index/index' })
      })
    }, 200)
  }
})
