const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: {
    code: '',
    tip: '内部券由店里发放。核销后获得次卡或订阅。',
    formError: ''
  },
  onCode(e) {
    this.setData({ code: e.detail.value, formError: '' })
  },
  onRedeem() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/packageExtra/login/login' })
      return
    }
    const code = (this.data.code || '').trim()
    if (!code) {
      this.setData({ formError: '请输入券码' })
      return
    }
    bridge.redeemVoucher(
      code,
      (data) => {
        wx.showModal({
          title: '核销成功',
          content: (data && data.message) || '已获得权益',
          showCancel: false
        })
        this.setData({ code: '', formError: '' })
      },
      (err) => this.setData({ formError: (err && err.detail) || '券无效' })
    )
  }
})
