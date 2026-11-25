/**
 * 登录页宿主：仅挂载 login-drawer，供无抽屉监听的页面回落。
 */
const loginGate = require('../../utils/login_gate')
const app = getApp()

Page({
  onShow() {
    if (app.globalData.isLogin) {
      wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/index/index' }) })
      return
    }
    loginGate.open((ok) => {
      if (ok) {
        wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/index/index' }) })
      } else {
        wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/index/index' }) })
      }
    })
  }
})
