const bridge = require('../api_bridge')
const app = getApp()

function fmt(ts) {
  const d = new Date(ts * 1000)
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes())
}

Page({
  data: { items: [] },
  onShow() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    this.load()
  },
  load() {
    bridge.listBookings(
      (list) => {
        const items = (list || []).map((b) => ({
          ...b,
          startText: fmt(b.start_ts),
          endText: fmt(b.end_ts)
        }))
        this.setData({ items })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '加载失败', icon: 'none' })
    )
  },
  onCancel(e) {
    const id = e.currentTarget.dataset.id
    wx.showModal({
      title: '取消预约',
      content: '将解冻时长并作废授权',
      success: (res) => {
        if (!res.confirm) return
        bridge.cancelBooking(
          id,
          () => {
            wx.showToast({ title: '已取消' })
            this.load()
          },
          (err) => wx.showToast({ title: (err && err.detail) || '取消失败', icon: 'none' })
        )
      }
    })
  },
  onOpenDoor() {
    bridge.requestDoorOpen(
      (data) => {
        if (data.accepted) wx.showToast({ title: '已请求里门' })
        else wx.showToast({ title: data.reason || '无法开门', icon: 'none' })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '请求失败', icon: 'none' })
    )
  }
})
