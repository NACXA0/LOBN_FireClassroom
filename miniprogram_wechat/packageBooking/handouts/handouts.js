const bridge = require('../../utils/api')

Page({
  data: {
    items: [],
    onsite: false,
    empty: false,
    error: false,
    loading: true
  },
  onShow() {
    this.load()
  },
  onPullDownRefresh() {
    this.load()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  load() {
    this.setData({ error: false, loading: true })
    bridge.listHandouts(
      (res) => {
        const items = (res && res.items) || []
        this.setData({
          items,
          onsite: !!(res && res.onsite),
          empty: !items.length,
          loading: false,
          error: false
        })
      },
      () => this.setData({ error: true, loading: false })
    )
  },
  onItem(e) {
    const id = e.currentTarget.dataset.id
    if (!id) return
    wx.navigateTo({ url: '/packageBooking/handoutDetail/handoutDetail?id=' + id })
  }
})
