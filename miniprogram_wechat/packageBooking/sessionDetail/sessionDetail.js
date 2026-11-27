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

Page({
  data: {
    id: 0,
    session: null,
    timeLabel: '',
    titleLabel: '',
    modeLabel: '',
    ctaLabel: '报名',
    ctaDisabled: true,
    disabledReason: '',
    busy: false,
    busyLate: false,
    formError: '',
    needBuy: false,
    netFail: false
  },
  _loadTimer: null,
  onLoad(options) {
    const id = Number(options.id || 0)
    this.setData({ id })
    if (id) this.load()
  },
  onPullDownRefresh() {
    this.load()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  load() {
    const id = this.data.id
    if (!id) return
    this.setData({ netFail: false, formError: '' })
    bridge.getCourseSession(
      id,
      (s) => this._apply(s),
      () => this.setData({ netFail: true })
    )
  },
  _apply(s) {
    if (!s) return
    const remaining = Number(s.remaining != null ? s.remaining : 0)
    const titleLabel = (s.title || '').trim() || (s.teacher_name ? s.teacher_name + '的课' : '约课')
    let ctaDisabled = false
    let disabledReason = ''
    let ctaLabel = '报名'
    if (s.status !== 'open' && s.status !== 'confirmed') {
      ctaDisabled = true
      disabledReason = '本场暂未开放报名'
      ctaLabel = '不可报名'
    } else if (remaining <= 0) {
      ctaDisabled = true
      disabledReason = '名额已满'
      ctaLabel = '已满'
    } else if (s.start_ts && s.start_ts <= Date.now() / 1000) {
      ctaDisabled = true
      disabledReason = '已开课'
      ctaLabel = '已开课'
    }
    this.setData({
      session: s,
      timeLabel: fmtRange(s.start_ts, s.end_ts),
      titleLabel,
      modeLabel: s.mode === 'quorum' ? '约满开课' : '定时开课',
      ctaLabel,
      ctaDisabled,
      disabledReason,
      netFail: false
    })
  },
  goTeacher() {
    const tid = this.data.session && this.data.session.teacher_id
    if (!tid) return
    wx.navigateTo({ url: '/packageBooking/teacherDetail/teacherDetail?id=' + tid })
  },
  goShop() {
    wx.navigateTo({ url: '/packageShop/shop/shop' })
  },
  onEnroll() {
    if (this.data.busy || this.data.ctaDisabled) return
    app.requireLogin((ok) => {
      if (!ok) return
      this._doEnroll()
    })
  },
  _doEnroll() {
    if (this.data.busy) return
    this.setData({ busy: true, formError: '', needBuy: false, busyLate: false })
    if (this._loadTimer) clearTimeout(this._loadTimer)
    this._loadTimer = setTimeout(() => {
      if (this.data.busy) this.setData({ busyLate: true })
    }, 400)
    bridge.enrollCourseSession(
      this.data.id,
      () => {
        if (this._loadTimer) clearTimeout(this._loadTimer)
        this.setData({ busy: false, busyLate: false })
        wx.showToast({ title: '报名成功' })
        this.load()
      },
      (err) => {
        if (this._loadTimer) clearTimeout(this._loadTimer)
        const detail = (err && err.detail) || '报名失败'
        const needBuy =
          String(detail).indexOf('次卡') >= 0 ||
          String(detail).indexOf('订阅') >= 0 ||
          String(detail).indexOf('购买') >= 0
        this.setData({ busy: false, busyLate: false, formError: detail, needBuy })
      }
    )
  }
})
