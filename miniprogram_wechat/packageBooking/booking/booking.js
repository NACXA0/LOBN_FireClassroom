const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function dayStr(d) {
  return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate())
}

function minutesToHM(m) {
  const h = Math.floor(m / 60)
  const mm = m % 60
  return pad(h) + ':' + pad(mm)
}

Page({
  data: {
    roomId: 1,
    roomName: '消防教室',
    policy: null,
    durationsPrimary: [30, 60, 90],
    durationsMore: [],
    showMoreDur: false,
    duration: 60,
    dayOptions: [],
    dayIndex: 0,
    slotOptions: [],
    slotIndex: 0,
    tip: '',
    busy: false,
    loadingLate: false,
    formError: '',
    needBuy: false,
    preferStartTs: 0,
    subscribeTmplIds: [],
    subscribeKeyById: {}
  },
  _loadTimer: null,
  onLoad(options) {
    const roomId = Number(options.roomId || 1)
    const preferStartTs = Number(options.startTs || 0)
    this.setData({ roomId, preferStartTs })
    const roomCached = cache.pubGet('roomName')
    if (roomCached && roomCached.data) {
      this.setData({ roomName: roomCached.data.name || '消防教室', roomId: roomCached.data.id || roomId })
    }
    bridge.getClassroom(
      (room) => {
        const name = room.name || '消防教室'
        const id = room.id || roomId
        cache.pubSet('roomName', { id, name })
        this.setData({ roomId: id, roomName: name })
      },
      () => {}
    )
    this.loadPolicy()
  },
  loadPolicy() {
    const cached = cache.pubGet('bookingPolicy')
    if (cached && cached.data) this._applyPolicy(cached.data)
    bridge.getBookingPolicy(
      (policy) => {
        cache.pubSet('bookingPolicy', policy)
        this._applyPolicy(policy)
      },
      () => {
        if (!this.data.policy) {
          this.setData({ tip: '策略加载失败，仍可尝试提交（服务端会校验）' })
          this.buildDays()
        }
      }
    )
  },
  _applyPolicy(policy) {
    const all = (policy.allowed_durations && policy.allowed_durations.length)
      ? policy.allowed_durations
      : [30, 60, 90, 120]
    const primary = all.slice(0, 3)
    const more = all.slice(3)
    const duration = primary.includes(60) ? 60 : primary[0]
    const ids = policy.subscribe_tmpl_ids || []
    const keys = policy.subscribe_tmpl_keys || {}
    const keyById = {}
    const order = ['booking_confirm', 'class_soon']
    let i = 0
    order.forEach((k) => {
      if (keys[k] && ids[i]) {
        keyById[ids[i]] = k
        i += 1
      }
    })
    this.setData({
      policy,
      durationsPrimary: primary,
      durationsMore: more,
      duration,
      roomName: policy.display_name || this.data.roomName,
      tip: policy.welcome_message || this._defaultTip(policy),
      subscribeTmplIds: ids,
      subscribeKeyById: keyById
    })
    this.buildDays()
  },
  _defaultTip(p) {
    return '开放 ' + minutesToHM(p.open_minute_start || 0) + '–' + minutesToHM(p.open_minute_end || 1440)
      + ' · 提前 ' + (p.min_notice_minutes || 0) + ' 分钟'
  },
  buildDays() {
    const p = this.data.policy || {}
    const maxDays = Math.max(1, Number(p.max_advance_days || 14))
    const mask = Number(p.weekday_mask == null ? 127 : p.weekday_mask)
    const overrides = {}
    ;(p.date_overrides || []).forEach((o) => { overrides[o.day] = o })
    const dayOptions = []
    const now = new Date()
    let preferDay = ''
    if (this.data.preferStartTs) {
      preferDay = dayStr(new Date(this.data.preferStartTs * 1000))
    }
    let dayIndex = 0
    for (let i = 0; i <= maxDays; i++) {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i)
      const key = dayStr(d)
      const ov = overrides[key]
      if (ov && ov.closed_all_day) continue
      const wd = (d.getDay() + 6) % 7
      if (!ov && !(mask & (1 << wd))) continue
      if (preferDay && key === preferDay) dayIndex = dayOptions.length
      dayOptions.push({ value: key, label: key + (ov ? '（特殊开放）' : '') })
    }
    this.setData({ dayOptions, dayIndex })
    this.buildSlots()
  },
  buildSlots() {
    const p = this.data.policy || {}
    const dayOptions = this.data.dayOptions
    if (!dayOptions.length) {
      this.setData({ slotOptions: [], tip: (this.data.tip || '') + ' · 无可选日期' })
      return
    }
    const day = dayOptions[this.data.dayIndex].value
    const overrides = {}
    ;(p.date_overrides || []).forEach((o) => { overrides[o.day] = o })
    const ov = overrides[day]
    let oStart = Number(p.open_minute_start || 0)
    let oEnd = Number(p.open_minute_end || 1440)
    if (ov && !ov.closed_all_day) {
      oStart = Number(ov.open_minute_start || 0)
      oEnd = Number(ov.open_minute_end || 1440)
    }
    const slot = Math.max(5, Number(p.slot_minutes || 30))
    const duration = Number(this.data.duration || slot)
    const notice = Math.max(0, Number(p.min_notice_minutes || 0)) * 60
    const nowSec = Date.now() / 1000
    const parts = day.split('-')
    const y = Number(parts[0])
    const m = Number(parts[1]) - 1
    const dd = Number(parts[2])
    const slotOptions = []
    let slotIndex = 0
    const prefer = this.data.preferStartTs
    for (let startMin = oStart; startMin + duration <= oEnd; startMin += slot) {
      const start = new Date(y, m, dd, Math.floor(startMin / 60), startMin % 60, 0, 0)
      const startTs = start.getTime() / 1000
      if (startTs < nowSec + notice) continue
      const endMin = startMin + duration
      if (prefer && Math.abs(startTs - prefer) < 1) slotIndex = slotOptions.length
      slotOptions.push({
        startTs,
        endTs: startTs + duration * 60,
        label: minutesToHM(startMin) + '–' + minutesToHM(endMin)
      })
    }
    this.setData({ slotOptions, slotIndex })
  },
  onDayChange(e) {
    this.setData({ dayIndex: Number(e.detail.value), preferStartTs: 0 })
    this.buildSlots()
  },
  onSlotChange(e) {
    this.setData({ slotIndex: Number(e.detail.value) })
  },
  onDuration(e) {
    const duration = Number(e.currentTarget.dataset.m)
    this.setData({ duration, preferStartTs: 0 })
    this.buildSlots()
  },
  toggleMoreDur() {
    this.setData({ showMoreDur: !this.data.showMoreDur })
  },
  /**
   * 订阅必须在点击同步栈里调用，再发预约。
   */
  onSubmit() {
    if (this.data.busy) return
    const slots = this.data.slotOptions
    if (!slots.length) {
      this.setData({ formError: '无可选时段' })
      return
    }
    app.requireLogin((ok) => {
      if (!ok) return
      this._submitAfterLogin()
    })
  },
  _submitAfterLogin() {
    if (this.data.busy) return
    this.setData({ busy: true, formError: '', loadingLate: false })
    if (this._loadTimer) clearTimeout(this._loadTimer)
    this._loadTimer = setTimeout(() => {
      if (this.data.busy) this.setData({ loadingLate: true })
    }, 400)

    const tmplIds = this.data.subscribeTmplIds || []
    if (!tmplIds.length) {
      this._postBooking([])
      return
    }
    // 同步调用栈：先授权，再在 complete 里 POST
    wx.requestSubscribeMessage({
      tmplIds: tmplIds.slice(0, 3),
      complete: (res) => {
        const accepted = []
        const map = this.data.subscribeKeyById || {}
        tmplIds.forEach((id) => {
          if (res && res[id] === 'accept' && map[id]) accepted.push(map[id])
        })
        this._postBooking(accepted)
      }
    })
  },
  goShop() {
    wx.navigateTo({ url: '/packageShop/shop/shop' })
  },
  _postBooking(acceptedKeys) {
    const slot = this.data.slotOptions[this.data.slotIndex]
    bridge.createBooking(
      slot.startTs,
      slot.endTs,
      this.data.roomId,
      (data) => {
        if (this._loadTimer) clearTimeout(this._loadTimer)
        this.setData({ busy: false, loadingLate: false })
        const pending = data && data.status === 'pending_confirm'
        wx.showToast({ title: pending ? '已提交待确认' : '预约成功' })
        setTimeout(() => wx.navigateTo({ url: '/packageUser/orders/orders' }), 500)
      },
      (err) => {
        if (this._loadTimer) clearTimeout(this._loadTimer)
        const detail = (err && err.detail) || '预约失败'
        const needBuy =
          String(detail).indexOf('次卡') >= 0 ||
          String(detail).indexOf('订阅') >= 0 ||
          String(detail).indexOf('购买') >= 0
        this.setData({
          busy: false,
          loadingLate: false,
          formError: detail,
          needBuy
        })
      },
      acceptedKeys
    )
  }
})
