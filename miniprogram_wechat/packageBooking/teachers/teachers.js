const bridge = require('../../utils/api')
const storeCtx = require('../../utils/store_ctx')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function timeLabel(startTs, endTs) {
  const a = new Date(startTs * 1000)
  const b = new Date(endTs * 1000)
  return pad(a.getHours()) + ':' + pad(a.getMinutes()) + '–' + pad(b.getHours()) + ':' + pad(b.getMinutes())
}

function dayLabel(day) {
  const parts = day.split('-')
  const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
  const names = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  return day + ' ' + names[d.getDay()]
}

Page({
  data: { days: [], error: false, opening: false },
  onShow() {
    this.load()
  },
  load() {
    bridge.teacherWeek(
      null,
      (data) => {
        const days = (data.days || [])
          .map((d) => ({
            day: d.day,
            dayLabel: dayLabel(d.day),
            shifts: (d.shifts || []).map((s) => ({
              ...s,
              timeLabel: timeLabel(s.start_ts, s.end_ts)
            }))
          }))
          .filter((d) => d.shifts.length > 0)
        this.setData({ days, error: false })
      },
      () => this.setData({ error: true })
    )
  },
  onTeacher(e) {
    const tid = Number(e.currentTarget.dataset.tid || 0)
    if (!tid) return
    wx.navigateTo({ url: '/packageBooking/teacherDetail/teacherDetail?id=' + tid })
  },
  onShift(e) {
    if (e.currentTarget.dataset.full) {
      wx.showToast({ title: '本场已满', icon: 'none' })
      return
    }
    if (this.data.opening) return
    const start = Number(e.currentTarget.dataset.start || 0)
    const end = Number(e.currentTarget.dataset.end || 0)
    const storeId = storeCtx.getSelectedId()
    if (!storeId) {
      wx.showToast({ title: '请先选择门店', icon: 'none' })
      return
    }
    app.requireLogin((ok) => {
      if (!ok) return
      this.setData({ opening: true })
      bridge.openChatThread(
        {
          kind: 'store_cs',
          peer_id: storeId,
          body: '想约这个时段到店',
          slot_start: start || null,
          slot_end: end || null
        },
        (thread) => {
          this.setData({ opening: false })
          const id = thread && thread.id
          if (!id) {
            wx.showToast({ title: '无法打开客服对话', icon: 'none' })
            return
          }
          wx.navigateTo({
            url:
              '/packageBooking/chat/chat?threadId=' +
              id +
              '&title=' +
              encodeURIComponent('门店客服') +
              '&kind=store_cs'
          })
        },
        (err) => {
          this.setData({ opening: false })
          wx.showToast({ title: (err && err.detail) || '无法打开客服对话', icon: 'none' })
        }
      )
    })
  }
})
