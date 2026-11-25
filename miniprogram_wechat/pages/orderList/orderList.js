const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function splitTs(ts) {
  const d = new Date(ts * 1000)
  return {
    day: d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()),
    hm: pad(d.getHours()) + ':' + pad(d.getMinutes())
  }
}

const STATUS_TEXT = {
  pending_pay: '待支付',
  pending_confirm: '待确认',
  booked: '已预约',
  active: '进行中',
  done: '已完成',
  cancelled: '已取消'
}

Page({
  data: { items: [], isLogin: false, cancelNoticeMin: 60, printerEnabled: false },
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 1 })
    }
    this.setData({ isLogin: !!app.globalData.isLogin })
    bridge.siteFeatures(
      (f) => this.setData({ printerEnabled: !!f.printer_enabled }),
      () => {}
    )
    if (!app.globalData.isLogin) {
      app.ensureSession((ok) => {
        this.setData({ isLogin: !!app.globalData.isLogin })
        if (ok && app.globalData.isLogin) this.load()
      })
      return
    }
    bridge.getBookingPolicy(
      (p) => this.setData({ cancelNoticeMin: p.cancel_min_notice_minutes || 60 }),
      () => {}
    )
    this.load()
  },
  onPullDownRefresh() {
    this.load()
    setTimeout(() => wx.stopPullDownRefresh(), 500)
  },
  goLogin() {
    wx.navigateTo({ url: '/packageExtra/login/login' })
  },
  goBook() {
    wx.navigateTo({ url: '/packageExtra/booking/booking' })
  },
  copyOrder(e) {
    wx.setClipboardData({ data: String(e.currentTarget.dataset.order || '') })
  },
  load() {
    const notice = (this.data.cancelNoticeMin || 60) * 60
    const now = Date.now() / 1000
    bridge.listBookings(
      (list) => {
        const items = (list || []).map((b) => {
          const s = splitTs(b.start_ts)
          const e = splitTs(b.end_ts)
          const canCancel =
            b.status === 'pending_pay' ||
            b.status === 'pending_confirm' ||
            (b.status === 'booked' && b.start_ts - now >= notice)
          const canInvoice = b.status === 'booked' || b.status === 'active' || b.status === 'done'
          const canPrint = b.status === 'booked' || b.status === 'active' || b.status === 'done'
          return {
            ...b,
            statusText: STATUS_TEXT[b.status] || b.status,
            startDay: s.day,
            startHm: s.hm,
            endDay: e.day,
            endHm: e.hm,
            canCancel,
            canInvoice,
            canPrint
          }
        })
        this.setData({ items })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '加载失败', icon: 'none' })
    )
  },
  onCancel(e) {
    const id = e.currentTarget.dataset.id
    wx.showModal({
      title: '取消预约',
      content: '确定取消这场预约？未开门的次卡次数将退回。',
      confirmText: '取消这场预约',
      confirmColor: '#c94a4a',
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
  onInvoice(e) {
    const orderId = e.currentTarget.dataset.order
    wx.showModal({
      title: '申请开票',
      editable: true,
      placeholderText: '发票抬头',
      success: (res) => {
        if (!res.confirm) return
        const title = (res.content || '').trim()
        if (!title) {
          wx.showToast({ title: '请填写抬头', icon: 'none' })
          return
        }
        bridge.requestInvoice(
          orderId,
          title,
          '',
          '',
          () => wx.showToast({ title: '已提交开票申请' }),
          (err) => wx.showToast({ title: (err && err.detail) || '提交失败', icon: 'none' })
        )
      }
    })
  },
  onOpenInner() {
    app.requireLogin((ok) => {
      if (!ok) return
      bridge.requestDoorOpen(
        'inner',
        (data) => {
          if (!data.accepted) {
            wx.showToast({ title: data.reason || '无法开门', icon: 'none' })
            return
          }
          const uid = (app.globalData.userProfile && app.globalData.userProfile.id) || 0
          if (uid) {
            cache.setOpenPermit(uid, {
              allowed: true,
              grant_id: data.grant_id,
              window_start: data.window_start,
              window_end: data.window_end
            })
          }
          wx.showToast({ title: data.message || '已请求里门', icon: 'none' })
        },
        (err) => {
          const uid = (app.globalData.userProfile && app.globalData.userProfile.id) || 0
          const hit = cache.getOpenPermit(uid)
          const msg =
            hit && hit.data && hit.data.allowed
              ? '网络慢，许可仍有效'
              : (err && err.detail) || '请求失败'
          wx.showToast({ title: msg, icon: 'none' })
        }
      )
    })
  },
  onPrint(e) {
    const id = Number(e.currentTarget.dataset.id)
    if (!id) return
    bridge.printJob(
      id,
      (data) => wx.showToast({ title: (data && data.message) || '已提交，请到前台取纸', icon: 'none' }),
      (err) => wx.showToast({ title: (err && err.detail) || '打印失败', icon: 'none' })
    )
  }
})
