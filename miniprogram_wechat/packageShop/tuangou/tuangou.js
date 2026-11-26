const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: {
    code: '',
    tip: '输入活动券码领取天卡或订阅。团购自建券已下线。',
    formError: ''
  },
  onCode(e) {
    this.setData({ code: e.detail.value, formError: '' })
  },
  onRedeem() {
    const code = (this.data.code || '').trim()
    if (!code) {
      this.setData({ formError: '请输入券码' })
      return
    }
    app.requireLogin((ok) => {
      if (!ok) return
      bridge.claimCampaign(
        code,
        (data) => {
          wx.showModal({
            title: '领取成功',
            content: (data && data.message) || '已获得权益',
            showCancel: false
          })
          this.setData({ code: '', formError: '' })
        },
        (err) => this.setData({ formError: (err && err.detail) || '券无效' })
      )
    })
  }
})
