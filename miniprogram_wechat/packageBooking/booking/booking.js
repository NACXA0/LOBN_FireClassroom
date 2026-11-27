const bridge = require('../../utils/api')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function fmtRange(start, end) {
  const a = new Date(start * 1000)
  const b = new Date(end * 1000)
  return (
    pad(a.getMonth() + 1) +
    '-' +
    pad(a.getDate()) +
    ' ' +
    pad(a.getHours()) +
    ':' +
    pad(a.getMinutes()) +
    '–' +
    pad(b.getHours()) +
    ':' +
    pad(b.getMinutes())
  )
}

function modeLabel(mode) {
  return mode === 'quorum' ? '约满开课' : '定时开课'
}

Page({
  data: {
    items: [],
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
    bridge.listCourseSessions(
      (res) => {
        const items = ((res && res.items) || []).map((s) => ({
          ...s,
          timeLabel: fmtRange(s.start_ts, s.end_ts),
          modeLabel: modeLabel(s.mode),
          titleLabel: (s.title || '').trim() || (s.teacher_name ? s.teacher_name + '的课' : '约课')
        }))
        this.setData({ items, empty: !items.length, loading: false, error: false })
      },
      () => this.setData({ error: true, loading: false })
    )
  },
  onItem(e) {
    const id = e.currentTarget.dataset.id
    if (!id) return
    wx.navigateTo({ url: '/packageBooking/sessionDetail/sessionDetail?id=' + id })
  }
})
