const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: { phones: [] },
  onShow() {
    bridge.siteFeatures(
      (f) => {
        const list = ((f.service && f.service.phones) || []).slice()
        const uid = (app.globalData.userProfile && app.globalData.userProfile.id) || 0
        if (list.length) {
          const idx = uid ? uid % list.length : 0
          const ordered = [list[idx]].concat(list.filter((_, i) => i !== idx))
          this.setData({
            phones: ordered.map((p, i) => ({ ...p, recommended: i === 0 }))
          })
        } else {
          this.setData({ phones: [] })
        }
      },
      () => {}
    )
  },
  onCall(e) {
    const phone = e.currentTarget.dataset.phone
    if (!phone) return
    wx.makePhoneCall({ phoneNumber: String(phone) })
  }
})
