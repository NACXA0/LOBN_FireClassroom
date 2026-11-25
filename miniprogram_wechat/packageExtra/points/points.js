const bridge = require('../../utils/api')

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

Page({
  data: { balance: 0, items: [] },
  onShow() {
    bridge.pointsMe(
      (data) => {
        if (data && data.enabled === false) {
          wx.showToast({ title: '积分已关闭', icon: 'none' })
          setTimeout(() => wx.navigateBack({ fail: () => wx.switchTab({ url: '/pages/user/user' }) }), 500)
          return
        }
        const items = (data.items || []).map((e) => {
          const d = new Date((e.created_at || 0) * 1000)
          return {
            ...e,
            timeLabel:
              d.getFullYear() +
              '-' +
              pad(d.getMonth() + 1) +
              '-' +
              pad(d.getDate())
          }
        })
        this.setData({ balance: data.balance || 0, items })
      },
      () => {}
    )
  }
})
