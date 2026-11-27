const bridge = require('../../utils/api')
const storeCtx = require('../../utils/store_ctx')
const app = getApp()

const STATUS_MAP = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开',
  closed: '关',
  fault: '故障'
}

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
    onSite: [],
    featured: null,
    next: null,
    nextLabel: '',
    facilities: [],
    peopleLabel: '在场 0 人',
    peopleNum: '0',
    promoPeople: 0,
    booking: null,
    bookingTime: '',
    canCheckIn: false,
    priceFen: null,
    priceYuan: '',
    listYuan: '',
    priceTitle: '',
    impulse: null,
    primary: null,
    ctaLabel: '',
    helpPhone: '',
    error: '',
    netFail: false,
    busy: false,
    busyLate: false
  },
  _loadTimer: null,
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 1 })
    }
    bridge.trackEvent('room', 'open')
    this.reload()
  },
  onPullDownRefresh() {
    this.reload()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  reload() {
    this.setData({ netFail: false, error: '' })
    bridge.classroomNow(
      (d) => this._apply(d),
      () => this.setData({ netFail: true })
    )
  },
  _apply(d) {
    const facilities = (d.facilities || []).map((f) => ({
      ...f,
      statusLabel: STATUS_MAP[f.status] || f.status || '未知'
    }))
    const priceFen = d.price && d.price.price_fen != null ? d.price.price_fen : null
    const listFen = d.price && d.price.list_price_fen
    const primary = d.primary || null
    let ctaLabel = ''
    if (primary) ctaLabel = primary.cta || ''
    const onSite = d.on_site || []
    const peopleLabel = d.people_label || '在场 0 人'
    const peopleMatch = String(peopleLabel).match(/(\d+)/)
    const peopleNum = peopleMatch ? peopleMatch[1] : '0'
    const next = d.next || null
    let nextLabel = ''
    if (next) {
      const t = next.start_ts ? fmtRange(next.start_ts, next.end_ts || next.start_ts) : ''
      nextLabel = (next.teacher_name || '老师') + (t ? ' · ' + t : '')
    }
    this.setData({
      onSite,
      featured: onSite.length === 1 ? onSite[0] : null,
      next,
      nextLabel,
      facilities,
      peopleLabel,
      peopleNum,
      promoPeople: (d.promo_people || 0) >= 4 ? d.promo_people : 0,
      booking: d.booking || null,
      bookingTime: d.booking ? fmtRange(d.booking.start_ts, d.booking.end_ts) : '',
      canCheckIn: !!d.can_check_in,
      priceFen,
      priceYuan: priceFen != null ? (priceFen / 100).toFixed(0) : '',
      listYuan: listFen && listFen > priceFen ? (listFen / 100).toFixed(0) : '',
      priceTitle: (d.price && d.price.title) || '',
      impulse: d.impulse || null,
      primary,
      ctaLabel,
      helpPhone: d.emergency_phone || (d.help_phones && d.help_phones[0]) || ''
    })
  },
  goTeachers() {
    wx.navigateTo({ url: '/packageBooking/teachers/teachers' })
  },
  goTeacher(e) {
    const id = Number((e.currentTarget.dataset && e.currentTarget.dataset.id) || 0)
    if (!id) {
      this.goTeachers()
      return
    }
    wx.navigateTo({ url: '/packageBooking/teacherDetail/teacherDetail?id=' + id })
  },
  goHandouts() {
    wx.navigateTo({ url: '/packageBooking/handouts/handouts' })
  },
  goShop() {
    wx.navigateTo({ url: '/packageShop/shop/shop' })
  },
  onHelp() {
    const phone = this.data.helpPhone
    if (!phone) return
    wx.makePhoneCall({ phoneNumber: String(phone) })
  },
  onPrimary() {
    const p = this.data.primary
    if (!p || this.data.busy) return
    app.requireLogin((ok) => {
      if (!ok) return
      if (p.kind === 'check_in') {
        this._checkIn(p.booking_id)
        return
      }
      bridge.trackEvent('room', 'impulse_tap', false, p.kind)
      this.goShop()
    })
  },
  _checkIn(bookingId) {
    this.setData({ busy: true, error: '' })
    if (this._loadTimer) clearTimeout(this._loadTimer)
    this._loadTimer = setTimeout(() => {
      if (this.data.busy) this.setData({ busyLate: true })
    }, 400)
    bridge.classroomCheckIn(
      bookingId,
      () => {
        if (this._loadTimer) clearTimeout(this._loadTimer)
        this.setData({ busy: false, busyLate: false })
        bridge.trackEvent('room', 'check_in', true)
        wx.showToast({ title: '已签到' })
        this.reload()
      },
      (err) => {
        if (this._loadTimer) clearTimeout(this._loadTimer)
        this.setData({
          busy: false,
          busyLate: false,
          error: (err && err.detail) || '签到失败'
        })
      }
    )
  }
})
