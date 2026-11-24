// 消防教室登录：对接自建 /api/auth/wechat
const bridge = require('../api_bridge')
const app = getApp()

Page({
  data: {
    appName: app.globalData.appName || '消防教室',
  },
  onLoad() {},
  onShow() {
    this.doLogin()
  },
  doLogin() {
    wx.showLoading({ title: '登录中' })
    bridge.loginWithWxCode(
      () => {
        wx.hideLoading()
        wx.showToast({ title: '登录成功' })
        setTimeout(() => wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/index/index' }) }), 500)
      },
      (err) => {
        wx.hideLoading()
        wx.showToast({ title: (err && err.detail) || '登录失败', icon: 'none' })
      }
    )
  },
  onTapLogin() {
    this.doLogin()
  }
})
