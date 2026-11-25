const bridge = require('../../utils/api')

Page({
  data: { items: [], me: null },
  onShow() {
    bridge.rankList(
      (data) => {
        if (data && data.enabled === false) {
          wx.showToast({ title: '排行已关闭', icon: 'none' })
          setTimeout(() => wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/user/user' }) }), 500)
          return
        }
        this.setData({ items: data.items || [], me: data.me || null })
      },
      () => {}
    )
  },
  goBook() {
    wx.navigateTo({ url: '/packageBooking/booking/booking' })
  }
})
