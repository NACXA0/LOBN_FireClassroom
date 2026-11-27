const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const storeCtx = require('../../utils/store_ctx')
const { getNavLayout } = require('../../utils/nav_layout')
const app = getApp()

const STATUS_MAP = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开启',
  closed: '关闭',
  fault: '故障'
}

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function formatHMS(ms) {
  const sec = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  const s = sec % 60
  return pad(h) + ':' + pad(m) + ':' + pad(s)
}

function weekdayLabel(ts) {
  const names = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  const d = new Date(ts * 1000)
  return names[d.getDay()] + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes())
}

function visualOf(status) {
  if (status === 'open') return 'open'
  if (status === 'fault') return 'fault'
  if (status === 'disconnected') return 'disconnected'
  return 'closed'
}

function stateLabelOf(status, busy) {
  if (busy) return '正在开'
  return STATUS_MAP[status] || '未知'
}

Page({
  data: {
    storeName: '',
    menuTop: 48,
    backSize: 32,
    heroH: 280,
    circleSize: 180,
    buttons: [],
    senseOnly: false,
    senseName: '里门',
    senseVisual: 'closed',
    senseStateLabel: '关闭',
    showService: false,
    showWifi: false,
    roomTitle: '开放中',
    roomSub: ' ',
    roomClickable: false,
    countdownMode: 'none',
    countdownText: '',
    nextDateLabel: '',
    next: null,
    packNum: '—',
    packLabel: '天',
    packSub: ' ',
    packWarn: false,
    permitAllowed: false,
    doorPolicy: null
  },
  _timer: null,
  _offset: 0,
  _targetMs: 0,
  _gateLoadTimer: null,
  _seenPoll: null,
  _busyTarget: '',
  _roomCache: null,
  _features: null,
  _facePrompted: false,
  _toastTimer: null,
  onLoad() {
    const nav = getNavLayout()
    const sys = wx.getSystemInfoSync()
    const winH = sys.windowHeight || 667
    const tabApprox = 70
    const heroH = Math.max(220, Math.floor((winH - nav.navTotal - tabApprox) * 0.5))
    const circleSize = Math.min(Math.floor(heroH * 0.62), Math.floor((sys.windowWidth || 375) * 0.42))
    this.setData({
      menuTop: nav.menuTop,
      backSize: nav.backSize,
      heroH,
      circleSize
    })
  },
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 0 })
    }
    bridge.trackEvent('drill', 'open')
    this._paintPermitCache()
    this._tickFromCache()
    this.loadFeatures()
    this.loadDoors()
    this.loadBoard()
    this.loadPermit()
    this.loadPack()
    this.loadFaceHint()
  },
  onHide() {
    this._clearTimer()
    this._stopSeenPoll()
  },
  onUnload() {
    this._clearTimer()
    this._stopSeenPoll()
    if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
  },
  onPullDownRefresh() {
    this.loadDoors()
    this.loadBoard()
    this.loadPermit(true)
    this.loadPack()
    setTimeout(() => wx.stopPullDownRefresh(), 600)
  },
  _uid() {
    return (app.globalData.userProfile && app.globalData.userProfile.id) || 0
  },
  _storeId() {
    return storeCtx.getSelectedId() || 0
  },
  _doorCacheKey() {
    return storeCtx.storeKey(this._storeId(), 'doorStatus')
  },
  _paintPermitCache() {
    const hit = cache.getOpenPermit(this._uid())
    if (hit && hit.data) {
      this.setData({ permitAllowed: !!hit.data.allowed })
    }
  },
  _needLogin(next) {
    app.requireLogin((ok) => {
      if (ok) next()
    })
  },
  _shortErr(msg) {
    const s = String(msg || '开门失败')
    return s.length > 14 ? s.slice(0, 14) : s
  },
  _toast(title) {
    const t = this._shortErr(title)
    if (!t) return
    wx.showToast({ title: t, icon: 'none', duration: 2000 })
  },
  _faceEnrolled() {
    const face = (app.globalData.userProfile && app.globalData.userProfile.face_status) || 'none'
    return face === 'accepted' || face === 'verified'
  },
  _promptFaceIfNeeded(force) {
    const policy = this.data.doorPolicy || (this._features && this._features.door_policy)
    const anySense = !!(policy && policy.any_sense)
    if (!anySense || this._faceEnrolled()) return false
    if (!force && this._facePrompted) return true
    this._facePrompted = true
    wx.showModal({
      title: '录入人脸',
      content: '本店需刷脸通行，完成一次录入即可。',
      confirmText: '去录入',
      cancelText: '稍后',
      success: (res) => {
        if (res.confirm) {
          this._needLogin(() => wx.navigateTo({ url: '/packageUser/faceEnroll/faceEnroll' }))
        }
      }
    })
    return true
  },
  _paintStoreName(store) {
    if (!store) return
    const name = (store.name || store.display_name || store.address_short || '').trim()
    if (!name) return
    this.setData({ storeName: name })
  },
  _applyDoor(room) {
    this._roomCache = room
    const policy = (room && room.door_policy) || this.data.doorPolicy || {}
    const gateP = policy.gate || {}
    const innerP = policy.inner || {}
    const hasGate = room.has_gate !== false && gateP.exists !== false
    const hasInner = room.has_inner !== false && innerP.exists !== false
    const gateStatus = (room.gate && room.gate.status) || 'disconnected'
    const innerStatus = (room.inner && room.inner.status) || 'unknown'
    const seen = (room.seen || {}) 
    const permit = this.data.permitAllowed
    const busyTarget = this._busyTarget
    const buttons = []

    const pushBtn = (target, name, status, cfg) => {
      if (!cfg || !cfg.show_button) return
      const connected = target === 'gate' ? !!(room.gate && room.gate.connected) : true
      const fault = status === 'fault' || status === 'disconnected' || (target === 'gate' && !connected)
      const busy = busyTarget === target
      let hint = ''
      let disabled = false
      if (fault) {
        disabled = true
        hint = status === 'fault' ? '故障' : '未连接'
      } else if (!permit) {
        disabled = true
        hint = '无到店权限'
      } else if (cfg.and_mode) {
        const ok = !!seen[target]
        if (!ok) {
          disabled = true
          hint = '未识别'
        } else {
          hint = '已识别'
        }
      }
      if (status === 'open' && !busy) {
        // 已开启再点不发；仍可点但不发请求（在 onDoorTap 拦截）
        hint = hint || '已开启'
      }
      buttons.push({
        target,
        name,
        status,
        visual: busy ? visualOf(status) : visualOf(status),
        stateLabel: stateLabelOf(status, busy),
        busy,
        loadingLate: busy && this.data.buttons.some((b) => b.target === target && b.loadingLate),
        disabled,
        hint,
        andMode: !!cfg.and_mode
      })
    }

    const gateTap =
      hasGate &&
      (gateP.show_button === true ||
        gateP.tap === true ||
        (gateP.tap !== false && !policy.gate && !policy.inner))
    const innerTap = hasInner && (innerP.show_button === true || innerP.tap === true)
    if (gateTap) {
      pushBtn('gate', '大门', gateStatus, { show_button: true, and_mode: !!gateP.and_mode })
    }
    if (innerTap) {
      pushBtn('inner', '里门', innerStatus, { show_button: true, and_mode: !!innerP.and_mode })
    }

    const senseOnly =
      !buttons.length &&
      ((hasGate && gateP.sense && !gateP.tap) || (hasInner && innerP.sense && !innerP.tap))
    let senseName = '里门'
    let senseStatus = innerStatus
    if (senseOnly) {
      if (hasInner && innerP.sense) {
        senseName = '里门'
        senseStatus = innerStatus
      } else if (hasGate && gateP.sense) {
        senseName = '大门'
        senseStatus = gateStatus
      }
    }

    const needSeenPoll = buttons.some((b) => b.andMode)
    if (needSeenPoll) this._startSeenPoll()
    else this._stopSeenPoll()

    this._innerSenseOnly = hasInner && !!innerP.sense && !innerP.tap
    this.setData(
      {
        doorPolicy: policy,
        buttons,
        senseOnly,
        senseName,
        senseVisual: visualOf(senseStatus),
        senseStateLabel: stateLabelOf(senseStatus, false)
      },
      () => this._refreshRoomCard()
    )
  },
  loadFeatures() {
    const sid = this._storeId()
    const cachedStore = storeCtx.getSelectedCached()
    if (cachedStore) this._paintStoreName(cachedStore)

    bridge.listStores(
      (res) => {
        const items = (res && res.items) || []
        if (!items.length) return
        let cur = items.find((s) => s.id === storeCtx.getSelectedId()) || items.find((s) => s.current) || items[0]
        storeCtx.setSelected(cur)
        this._paintStoreName(cur)
      },
      () => {}
    )

    bridge.siteFeatures(
      (f) => {
        this._features = f
        const id = f.store_id || storeCtx.getSelectedId() || 1
        cache.pubSet(storeCtx.storeKey(id, 'features'), f, Date.now() + 60 * 1000)
        cache.pubSet('features', f, Date.now() + 60 * 1000)
        if (f.media_public_base) {
          app.globalData.media_public_base = f.media_public_base
          app.globalData.mediaPublicBase = f.media_public_base
        }
        if (!storeCtx.getSelectedId()) {
          storeCtx.setSelected({
            id,
            name: f.display_name,
            address_short: f.address_short,
            has_gate: f.has_gate,
            has_inner: f.has_inner
          })
        }
        this._paintStoreName({ id, name: f.display_name, address_short: f.address_short })
        if (f.door_policy) this.setData({ doorPolicy: f.door_policy })
        const phones = (f.service && f.service.phones) || []
        const showService = !!(phones.length || (f.service_qr_url || '').trim())
        const wifi = f.wifi || {}
        const showWifi = !!(wifi.show && wifi.ssid)
        const anySense = !!(f.door_policy && f.door_policy.any_sense)
        this.setData({ showService, showWifi })
        this._maybePromptFace(anySense)
      },
      () => {}
    )
  },
  goStores() {
    wx.navigateTo({ url: '/packageBooking/stores/stores' })
  },
  loadDoors() {
    bridge.doorStatus(
      (room) => {
        const id = room.store_id || this._storeId() || 1
        cache.pubSet(storeCtx.storeKey(id, 'doorStatus'), room)
        cache.pubSet('doorStatus', room)
        this._applyDoor(room)
      },
      () => {
        const entry = cache.pubGet(this._doorCacheKey()) || cache.pubGet('doorStatus')
        if (entry && entry.data) this._applyDoor(entry.data)
      }
    )
  },
  loadPermit(force) {
    if (!app.globalData.isLogin) return
    const uid = this._uid()
    const hit = cache.getOpenPermit(uid)
    if (hit && hit.data) {
      this.setData({ permitAllowed: !!hit.data.allowed })
      if (!force && !hit.softStale) {
        if (this._roomCache) this._applyDoor(this._roomCache)
        return
      }
    }
    const run = () => {
      bridge.doorPermit(
        (p) => {
          const userId = this._uid() || uid
          if (!userId) return
          cache.setOpenPermit(userId, p || { allowed: false })
          this.setData({ permitAllowed: !!(p && p.allowed) }, () => {
            if (this._roomCache) this._applyDoor(this._roomCache)
          })
        },
        () => {}
      )
    }
    if (uid) run()
    else app.ensureSession(() => run())
  },
  loadBoard() {
    const sid = this._storeId()
    const cached = cache.pubGet(storeCtx.storeKey(sid, 'teacherBoard'))
    if (cached && cached.data) this._applyBoard(cached.data)
    bridge.teacherBoard(
      (board) => {
        const id = (board && board.store_id) || sid || 1
        cache.pubSet(storeCtx.storeKey(id, 'teacherBoard'), board)
        this._applyBoard(board)
      },
      () => {}
    )
  },
  _applyBoard(board) {
    const serverTs = Number(board.server_ts) || Date.now()
    this._offset = serverTs - Date.now()
    const next = board.next || null
    this.setData({ next }, () => this._refreshRoomCard())
    if (next && next.start_ts) {
      this._targetMs = serverTs + Number(next.starts_in_sec || 0) * 1000
      this._startCountdown()
    } else {
      this._clearTimer()
      this.setData({ countdownMode: 'none', countdownText: '' })
    }
  },
  _refreshRoomCard() {
    const next = this.data.next
    let roomTitle = '开放中'
    let roomSub = ' '
    let roomClickable = false
    if (this.data.countdownMode === 'tick' && this.data.countdownText) {
      roomTitle = this.data.countdownText
      roomSub = next && next.teacher_name ? next.teacher_name : '下场'
      roomClickable = !!next
    } else if (this.data.countdownMode === 'date' && this.data.nextDateLabel) {
      roomTitle = this.data.nextDateLabel
      roomSub = next && next.teacher_name ? next.teacher_name : '下场'
      roomClickable = !!next
    } else if (next && next.teacher_name) {
      roomTitle = next.teacher_name
      roomSub = next.remaining > 0 ? '余 ' + next.remaining : ' '
      roomClickable = true
    } else if (this._innerSenseOnly) {
      roomSub = '刷脸通行'
    }
    this.setData({ roomTitle, roomSub, roomClickable })
  },
  _tickFromCache() {
    if (!this._targetMs) return
    this._updateCountdown()
  },
  _startCountdown() {
    this._clearTimer()
    this._updateCountdown()
    this._timer = setInterval(() => this._updateCountdown(), 1000)
  },
  _clearTimer() {
    if (this._timer) {
      clearInterval(this._timer)
      this._timer = null
    }
  },
  _updateCountdown() {
    if (!this._targetMs) {
      this.setData({ countdownMode: 'none' })
      return
    }
    const remain = this._targetMs - (Date.now() + this._offset)
    if (remain <= 0) {
      this._clearTimer()
      this.setData({ countdownMode: 'none' })
      return
    }
    if (remain > 24 * 3600 * 1000) {
      const next = this.data.next
      this.setData(
        {
          countdownMode: 'date',
          nextDateLabel: next ? weekdayLabel(next.start_ts) : '',
          countdownText: ''
        },
        () => this._refreshRoomCard()
      )
      return
    }
    this.setData({ countdownMode: 'tick', countdownText: formatHMS(remain) }, () => this._refreshRoomCard())
  },
  _startSeenPoll() {
    if (this._seenPoll) return
    this._seenPoll = setInterval(() => {
      if (!app.globalData.isLogin) return
      bridge.doorStatus(
        (room) => {
          cache.pubSet('doorStatus', room)
          this._applyDoor(room)
        },
        () => {}
      )
    }, 3000)
  },
  _stopSeenPoll() {
    if (this._seenPoll) {
      clearInterval(this._seenPoll)
      this._seenPoll = null
    }
  },
  loadFaceHint() {
    const policy = this.data.doorPolicy || (this._features && this._features.door_policy)
    const anySense = !!(policy && policy.any_sense)
    if (!anySense || !app.globalData.isLogin) return
    bridge.me(
      (u) => {
        if (u) {
          app.globalData.userProfile = Object.assign({}, app.globalData.userProfile || {}, u)
        }
        this._promptFaceIfNeeded(false)
      },
      () => this._promptFaceIfNeeded(false)
    )
  },
  _maybePromptFace(anySense) {
    if (!anySense || !app.globalData.isLogin) return
    this._promptFaceIfNeeded(false)
  },
  loadPack() {
    if (!app.globalData.isLogin) {
      this.setData({
        packNum: '—',
        packLabel: '天',
        packSub: '未开通',
        packWarn: false
      })
      return
    }
    bridge.shopMe(
      (s) => {
        const remain = (s && s.session_remaining) || 0
        if (s && s.subscription_active && s.subscription_expire_ts) {
          const left = s.subscription_expire_ts - Date.now() / 1000
          const d = new Date(s.subscription_expire_ts * 1000)
          const md = pad(d.getMonth() + 1) + '-' + pad(d.getDate())
          if (left > 0 && left <= 7 * 86400) {
            this.setData({
              packNum: String(Math.max(1, Math.ceil(left / 86400))),
              packLabel: '天',
              packSub: md + ' 到期',
              packWarn: true
            })
            return
          }
          if (left > 0) {
            this.setData({
              packNum: '∞',
              packLabel: '订阅',
              packSub: md + ' 到期',
              packWarn: false
            })
            return
          }
        }
        if (remain > 0) {
          this.setData({
            packNum: String(remain),
            packLabel: '天',
            packSub: remain <= 3 ? '将用尽' : ' ',
            packWarn: remain <= 3
          })
          return
        }
        this.setData({
          packNum: '0',
          packLabel: '天',
          packSub: '未开通',
          packWarn: true
        })
      },
      () => {}
    )
  },
  onDoorTap(e) {
    const target = e.currentTarget.dataset.target === 'inner' ? 'inner' : 'gate'
    const btn = (this.data.buttons || []).find((b) => b.target === target)
    if (!btn || btn.busy) return
    if (btn.status === 'open') return
    if (btn.disabled) {
      this._toast(btn.hint || '暂时不能开')
      return
    }
    const policy = this.data.doorPolicy || {}
    const cfg = policy[target] || {}
    if (cfg.sense && !this._faceEnrolled()) {
      this._promptFaceIfNeeded(true)
      return
    }
    this._needLogin(() => this._requestDoor(target))
  },
  _requestDoor(target) {
    if (this._busyTarget) return
    this._busyTarget = target
    this._paintBusy(target, true, false)
    if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
    this._gateLoadTimer = setTimeout(() => {
      if (this._busyTarget === target) this._paintBusy(target, true, true)
    }, 400)
    bridge.requestDoorOpen(
      target,
      (data) => {
        if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
        this._busyTarget = ''
        this._paintBusy(target, false, false)
        if (data && data.accepted) {
          this._toast(data.message || '正在开门')
          bridge.trackEvent('drill', 'door_open', true)
          try {
            wx.vibrateShort({ type: 'light' })
          } catch (e) {}
          const uid = this._uid()
          if (uid) {
            cache.setOpenPermit(uid, {
              allowed: true,
              grant_id: data.grant_id,
              window_start: data.window_start,
              window_end: data.window_end
            })
            this.setData({ permitAllowed: true })
          }
          if (data.doors) {
            cache.pubSet('doorStatus', data.doors)
            this._applyDoor(data.doors)
          }
        } else {
          if (data && data.reason && data.reason.indexOf('没有有效') >= 0) {
            const uid = this._uid()
            if (uid) cache.setOpenPermit(uid, { allowed: false })
            this.setData({ permitAllowed: false })
          }
          this._toast((data && data.reason) || '开门失败')
          if (this._roomCache) this._applyDoor(this._roomCache)
        }
      },
      (err) => {
        if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
        this._busyTarget = ''
        this._paintBusy(target, false, false)
        const hit = cache.getOpenPermit(this._uid())
        const hasPermit = !!(hit && hit.data && hit.data.allowed)
        this._toast((err && err.detail) || (hasPermit ? '网络慢，许可仍有效' : '网络不好，请重试'))
        if (this._roomCache) this._applyDoor(this._roomCache)
      }
    )
  },
  _paintBusy(target, busy, late) {
    const buttons = (this.data.buttons || []).map((b) => {
      if (b.target !== target) return b
      return {
        ...b,
        busy,
        loadingLate: !!late,
        stateLabel: busy ? '正在开' : stateLabelOf(b.status, false)
      }
    })
    this.setData({ buttons })
  },
  onBook() {
    this._needLogin(() => wx.navigateTo({ url: '/packageBooking/booking/booking' }))
  },
  onService() {
    wx.navigateTo({ url: '/packageUser/service/service' })
  },
  onGuide() {
    wx.navigateTo({ url: '/packageUser/guide/guide' })
  },
  onWifi() {
    wx.navigateTo({ url: '/packageUser/wifi/wifi' })
  },
  onRoomCard() {
    if (!this.data.roomClickable) return
    wx.navigateTo({ url: '/packageBooking/teachers/teachers' })
  },
  onPack() {
    this._needLogin(() => wx.navigateTo({ url: '/packageShop/entitlement/entitlement' }))
  }
})
