const bridge = require('../api_bridge')
const app = getApp()

Page({
  data: {
    code: '',
    tip: '美团/抖音本轮暂不可用。自建券可核销进余额。核销成功不等于门已开。'
  },
  onCode(e) {
    this.setData({ code: e.detail.value })
  },
  onRedeem() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    const code = (this.data.code || '').trim()
    if (!code) {
      wx.showToast({ title: '请输入券码', icon: 'none' })
      return
    }
    bridge.redeemVoucher(
      code,
      (data) => {
        wx.showModal({
          title: '核销成功',
          content: (data && data.message) || ('已入账 ' + (data.minutes || 0) + ' 分钟'),
          showCancel: false
        })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '核销失败', icon: 'none' })
    )
  },
  onClaim() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    const code = (this.data.code || '').trim()
    bridge.claimCoupon(
      code,
      () => wx.showToast({ title: '已领取' }),
      (err) => wx.showToast({ title: (err && err.detail) || '领取失败', icon: 'none' })
    )
  }
})
