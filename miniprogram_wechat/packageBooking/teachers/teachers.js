const bridge = require('../../utils/api')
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
  data: { days: [], error: false },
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
  onShift(e) {
    if (e.currentTarget.dataset.full) {
      wx.showToast({ title: '本场已满', icon: 'none' })
      return
    }
    const start = Number(e.currentTarget.dataset.start || 0)
    app.requireLogin((ok) => {
      if (!ok) return
      wx.navigateTo({ url: '/packageBooking/booking/booking?startTs=' + start })
    })
  }
})
