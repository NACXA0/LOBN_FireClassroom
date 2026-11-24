const bridge = require('../api_bridge')
const app = getApp()

Page({
  data: {
    packages: [],
    tip: '微信支付尚未开通。开发环境可用模拟购买；生产环境此接口返回 501。'
  },
  onShow() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    bridge.listPackages(
      (data) => this.setData({ packages: (data && data.items) || [] }),
      () => {}
    )
  },
  onBuy(e) {
    const minutes = Number(e.currentTarget.dataset.minutes)
    const key = 'mini-' + Date.now() + '-' + Math.random().toString(16).slice(2)
    bridge.purchaseMinutes(
      minutes,
      key,
      (data) => {
        if (data && data.simulated) {
          wx.showToast({ title: '模拟入账（非真实支付）', icon: 'none' })
        } else {
          wx.showToast({ title: '已购买' })
        }
      },
      (err) => wx.showToast({ title: (err && err.detail) || '不可购买', icon: 'none' })
    )
  }
})
