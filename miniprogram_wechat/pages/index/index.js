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

Page({
  data: {
    gateText: '…',
    innerText: '…',
    gateStatus: 'unknown',
    innerStatus: 'unknown',
    gateConnected: false,
    gateDisabled: false,
    gateBtnLabel: '开大门',
    gateBusy: false,
    gateLoadingLate: false,
    gateError: '',
    doorStale: false,
    showSkel: false,
    next: null,
    countdownMode: 'none',
    countdownText: '',
    nextDateLabel: '',
    emergencyPhone: '',
    openMsg: '',
    solidGlass: false,
    permitAllowed: false,
    heroes: [],
    addressShort: '',
    storeName: '',
    hasGate: true,
    hasInner: true,
    showGateBtn: true,
    showInnerLink: true,
    primaryIsInner: false,
    menuTop: 48,
    sidePad: 8,
    navTotal: 88,
    backSize: 32,
    mainMode: 'door',
    nearStore: false,
    warnText: '',
    warnLevel: '',
    warnProductId: 0,
    wrongHint: '',
    ctaLabel: '开门',
    ctaDisabled: false,
    ctaReason: '',
    ctaKind: 'open',
    doorSheet: false
  },
  _timer: null,
  _offset: 0,
  _targetMs: 0,
  _gateLoadTimer: null,
  onLoad() {
    const nav = getNavLayout()
    this.setData({
      solidGlass: !!nav.solidGlass,
      menuTop: nav.menuTop,
      sidePad: nav.sidePad,
      navTotal: nav.navTotal,
      backSize: nav.backSize
    })
  },
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 0 })
    }
    bridge.trackEvent('drill', 'open')
    this._paintDoorCache()
    this._paintPermitCache()
    this._tickFromCache()
    this.loadFeatures()
    this.loadDoors()
    this.loadBoard()
    this.loadPermit()
    this.loadWarn()
    this.detectNear()
    this.loadWrongHint()
    this.refreshCta()
  },
  onHide() {
    this._clearTimer()
  },
  onUnload() {
    this._clearTimer()
    if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
  },
  onPullDownRefresh() {
    this.loadDoors()
    this.loadBoard()
    this.loadPermit(true)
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
  _paintDoorCache() {
    const entry = cache.pubGet(this._doorCacheKey()) || cache.pubGet('doorStatus')
    if (!entry || !entry.data) {
      this.setData({ showSkel: true })
      setTimeout(() => {
        if (this.data.showSkel) this.setData({ showSkel: false })
      }, 200)
      return
    }
    this._applyDoor(entry.data, cache.isSoftStale(entry, cache.PUB_SOFT_TTL))
  },
  _paintPermitCache() {
    const hit = cache.getOpenPermit(this._uid())
    if (hit && hit.data) {
      this.setData({ permitAllowed: !!hit.data.allowed })
    }
  },
  _applyDoor(room, stale) {
    const hasGate = room.has_gate !== false
    const hasInner = room.has_inner !== false
    const gate = (room.gate && room.gate.status) || 'disconnected'
    const connected = !!(room.gate && room.gate.connected)
    const inner = (room.inner && room.inner.status) || 'unknown'
    const primaryIsInner = !hasGate && hasInner
    const showGateBtn = hasGate || primaryIsInner
    const showInnerLink = hasInner && hasGate
    let gateDisabled = false
    let gateBtnLabel = '开大门'
    let gateError = ''
    if (primaryIsInner) {
      gateBtnLabel = '开里门'
      gateDisabled = false
    } else if (hasGate) {
      gateDisabled = !connected
      gateError = gateDisabled ? '大门未连接' : this.data.gateError === '大门未连接' ? '' : this.data.gateError
    }
    this.setData({
      showSkel: false,
      hasGate,
      hasInner,
      showGateBtn,
      showInnerLink,
      primaryIsInner,
      gateStatus: gate,
      innerStatus: inner,
      gateText: hasGate ? STATUS_MAP[gate] || '未知' : '—',
      innerText: hasInner ? STATUS_MAP[inner] || '未知' : '—',
      gateConnected: connected,
      gateDisabled,
      gateBtnLabel,
      doorStale: !!stale,
      gateError
    })
  },
  _paintStoreName(store) {
    if (!store) return
    const name = (store.name || store.display_name || store.address_short || '').trim()
    if (!name) return
    this.setData({
      storeName: name,
      addressShort: store.address_short || name
    })
  },
  loadFeatures() {
    const sid = this._storeId()
    const cachedStore = storeCtx.getSelectedCached()
    if (cachedStore) this._paintStoreName(cachedStore)

    const cached =
      cache.pubGet(storeCtx.storeKey(sid, 'features')) ||
      cache.pubGet('features') ||
      cache.pubGet('selectedStore')
    if (cached && cached.data) {
      const f = cached.data
      this._paintStoreName({
        id: f.store_id || f.id,
        name: f.display_name || f.name,
        address_short: f.address_short,
        has_gate: f.has_gate,
        has_inner: f.has_inner
      })
      this.setData({
        hasGate: f.has_gate !== false,
        hasInner: f.has_inner !== false
      })
      if (f.id && !sid) storeCtx.setSelected(f)
      else if (f.store_id && !sid) {
        storeCtx.setSelected({
          id: f.store_id,
          name: f.display_name,
          address_short: f.address_short,
          has_gate: f.has_gate,
          has_inner: f.has_inner
        })
      }
    }

    // 列表选默认门店并展示名称（无本地选择时取第一家）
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
        const id = f.store_id || storeCtx.getSelectedId() || 1
        cache.pubSet(storeCtx.storeKey(id, 'features'), f, Date.now() + 60 * 1000)
        cache.pubSet('features', f, Date.now() + 60 * 1000)
        if (f.media_public_base) {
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
        this._paintStoreName({
          id,
          name: f.display_name,
          address_short: f.address_short
        })
        this.setData({
          hasGate: f.has_gate !== false,
          hasInner: f.has_inner !== false
        })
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
        this._applyDoor(room, false)
        app.preloadExtra && app.preloadExtra()
      },
      () => {
        const entry = cache.pubGet(this._doorCacheKey()) || cache.pubGet('doorStatus')
        if (entry && entry.data) this._applyDoor(entry.data, true)
        this.setData({ showSkel: false })
      }
    )
    bridge.getClassroom(
      (room) => {
        if (room && (room.gate || room.inner)) {
          const id = room.store_id || this._storeId() || 1
          cache.pubSet(storeCtx.storeKey(id, 'doorStatus'), room)
          this._applyDoor(room, false)
        }
      },
      () => {}
    )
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
  /** 先读许可缓存，再拉网；软过期也先用后刷 */
  loadPermit(force) {
    if (!app.globalData.isLogin) return
    const uid = this._uid()
    const hit = cache.getOpenPermit(uid)
    if (hit && hit.data) {
      this.setData({ permitAllowed: !!hit.data.allowed })
      if (!force && !hit.softStale) return
    }
    const run = () => {
      const id = this._uid()
      if (!id && !app.globalData.isLogin) return
      bridge.doorPermit(
        (p) => {
          const userId = this._uid() || id
          if (!userId) return
          cache.setOpenPermit(userId, p || { allowed: false })
          this.setData({ permitAllowed: !!(p && p.allowed) }, () => this.refreshCta())
        },
        () => {
          // 失败保留旧许可缓存
        }
      )
    }
    if (uid) {
      run()
      return
    }
    app.ensureSession(() => run())
  },
  _applyBoard(board) {
    const serverTs = Number(board.server_ts) || Date.now()
    this._offset = serverTs - Date.now()
    const next = board.next || null
    const onSite = board.on_site || []
    const featured = board.featured || []
    const heroes = []
    const seen = {}
    onSite.forEach((t) => {
      if (!t || !t.id || seen[t.id]) return
      seen[t.id] = true
      heroes.push({
        id: t.id,
        name: t.name,
        avatar_url: t.avatar_url || '',
        start_ts: 0,
        statusLabel: '在场'
      })
    })
    featured.forEach((t) => {
      if (!t || !t.id || seen[t.id]) return
      seen[t.id] = true
      heroes.push({
        id: t.id,
        name: t.name,
        avatar_url: t.avatar_url || '',
        start_ts: next && next.teacher_id === t.id ? next.start_ts : 0,
        statusLabel: next && next.teacher_id === t.id ? '下一场' : t.title || '老师'
      })
    })
    if (!heroes.length && next) {
      heroes.push({
        id: next.teacher_id || 0,
        name: next.teacher_name,
        avatar_url: '',
        start_ts: next.start_ts,
        statusLabel: '下一场'
      })
    }
    heroes.sort((a, b) => {
      const ao = a.statusLabel === '在场' ? 0 : 1
      const bo = b.statusLabel === '在场' ? 0 : 1
      return ao - bo
    })
    this.setData(
      {
        next,
        emergencyPhone: board.emergency_phone || '',
        heroes
      },
      () => this.refreshCta()
    )
    if (next && next.start_ts) {
      this._targetMs = serverTs + Number(next.starts_in_sec || 0) * 1000
      this._startCountdown()
    } else {
      this._clearTimer()
      this.setData({ countdownMode: 'none', countdownText: '' })
    }
  },
  onHero(e) {
    const start = Number(e.currentTarget.dataset.start || 0)
    const url = start
      ? '/packageBooking/teachers/teachers?startTs=' + start
      : '/packageBooking/teachers/teachers'
    wx.navigateTo({ url })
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
      this.setData({
        countdownMode: 'date',
        nextDateLabel: next ? weekdayLabel(next.start_ts) : '',
        countdownText: ''
      })
      return
    }
    this.setData({ countdownMode: 'tick', countdownText: formatHMS(remain) })
  },
  _shortErr(msg) {
    const s = String(msg || '开门失败')
    return s.length > 14 ? s.slice(0, 14) : s
  },
  _needLogin(next) {
    app.requireLogin((ok) => {
      if (ok) next()
    })
  },
  noop() {},
  _setTabBarHidden(hidden) {
    try {
      if (hidden) wx.hideTabBar({ animation: false })
      else wx.showTabBar({ animation: false })
    } catch (e) {}
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ hidden: !!hidden })
    }
  },
  onOpenGate() {
    if (this.data.gateBusy) return
    // 仅一扇门时直接开；两扇则二次确认选择
    const both = this.data.hasGate && this.data.hasInner
    if (!both) {
      const target = this.data.hasInner && !this.data.hasGate ? 'inner' : 'gate'
      this._needLogin(() => this._requestDoor(target))
      return
    }
    this.setData({ doorSheet: true })
    this._setTabBarHidden(true)
  },
  closeDoorSheet() {
    this.setData({ doorSheet: false })
    this._setTabBarHidden(false)
  },
  onPickDoor(e) {
    const target = e.currentTarget.dataset.target === 'inner' ? 'inner' : 'gate'
    this.setData({ doorSheet: false })
    this._setTabBarHidden(false)
    this._needLogin(() => this._requestDoor(target))
  },
  onOpenInner() {
    this._needLogin(() => this._requestDoor('inner'))
  },
  _requestDoor(target) {
    if (this.data.gateBusy) return
    this.setData({
      gateBusy: true,
      gateLoadingLate: false,
      gateError: '',
      openMsg: ''
    })
    if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
    this._gateLoadTimer = setTimeout(() => {
      if (this.data.gateBusy) this.setData({ gateLoadingLate: true })
    }, 400)
    bridge.requestDoorOpen(
      target,
      (data) => {
        if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
        this.setData({ gateBusy: false, gateLoadingLate: false })
        if (data && data.accepted) {
          this.setData({ openMsg: data.message || '已请求，请稍候' })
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
            this._applyDoor(data.doors, false)
          }
        } else {
          if (data && data.reason && data.reason.indexOf('没有有效') >= 0) {
            const uid = this._uid()
            if (uid) cache.setOpenPermit(uid, { allowed: false })
            this.setData({ permitAllowed: false })
          }
          this.setData({
            gateError: this._shortErr((data && data.reason) || '开门失败')
          })
        }
      },
      (err) => {
        if (this._gateLoadTimer) clearTimeout(this._gateLoadTimer)
        const hit = cache.getOpenPermit(this._uid())
        const hasPermit = !!(hit && hit.data && hit.data.allowed)
        const netMsg = hasPermit ? '网络慢，许可仍有效' : '网络不好，请重试'
        this.setData({
          gateBusy: false,
          gateLoadingLate: false,
          gateError: this._shortErr((err && err.detail) || netMsg)
        })
      }
    )
  },
  onBook() {
    this._needLogin(() => wx.navigateTo({ url: '/packageBooking/booking/booking' }))
  },
  onWeek() {
    wx.navigateTo({ url: '/packageBooking/teachers/teachers' })
  },
  onFace() {
    this._needLogin(() => wx.navigateTo({ url: '/packageUser/faceEnroll/faceEnroll' }))
  },
  onCall() {
    const phone = this.data.emergencyPhone
    if (!phone) return
    wx.makePhoneCall({ phoneNumber: phone })
  },
  loadWarn() {
    if (!app.globalData.isLogin) {
      this.setData({ warnText: '', warnLevel: '', warnProductId: 0 })
      return
    }
    bridge.shopMe(
      (s) => {
        bridge.listProducts(
          (plist) => {
            const items = (plist && plist.items) || plist || []
            const packs = (Array.isArray(items) ? items : []).filter((p) => p.kind === 'session_pack')
            const single = packs.find((p) => (p.visit_count || 0) <= 1) || packs[0]
            const singleFen = single ? single.price_fen : 0
            const singleLabel = singleFen ? '¥' + (singleFen / 100).toFixed(0) + '/天' : ''
            const remain = (s && s.session_remaining) || 0
            let warnText = ''
            let warnLevel = ''
            let warnProductId = 0
            if (remain === 1) {
              warnText =
                '将用尽：还剩 1 天，用完后按天付费' +
                (singleLabel ? '（' + singleLabel + '）' : '')
              warnLevel = 'danger'
              warnProductId = (single && single.id) || 0
            } else if (remain > 0 && remain <= 3) {
              warnText =
                '天卡还剩 ' +
                remain +
                ' 天，用完后按天付费' +
                (singleLabel ? '（' + singleLabel + '）' : '')
              warnLevel = ''
            } else if (s && s.subscription_active && s.subscription_expire_ts) {
              const left = s.subscription_expire_ts - Date.now() / 1000
              if (left > 0 && left <= 7 * 86400) {
                const d = new Date(s.subscription_expire_ts * 1000)
                warnText =
                  '订阅将于 ' +
                  d.getFullYear() +
                  '-' +
                  pad(d.getMonth() + 1) +
                  '-' +
                  pad(d.getDate()) +
                  ' 到期'
                warnLevel = ''
              }
            }
            this.setData({ warnText, warnLevel, warnProductId })
          },
          () => {
            const remain = (s && s.session_remaining) || 0
            if (remain > 0 && remain <= 3) {
              this.setData({
                warnText: remain === 1 ? '将用尽：还剩 1 天' : '天卡还剩 ' + remain + ' 天',
                warnLevel: remain === 1 ? 'danger' : '',
                warnProductId: 0
              })
            }
          }
        )
      },
      () => {}
    )
  },
  onWarnTap() {
    if (this.data.warnLevel !== 'danger') return
    bridge.trackEvent('drill', 'warn_tap', true)
    wx.navigateTo({ url: '/packageShop/shop/shop' })
  },
  detectNear() {
    const sid = this._storeId()
    bridge.listStores(
      (res) => {
        const items = (res && res.items) || []
        const cur = items.find((s) => s.id === sid) || items[0]
        if (!cur || !cur.has_location) {
          this.setData({ nearStore: false }, () => this.refreshCta())
          return
        }
        wx.getLocation({
          type: 'gcj02',
          success: (loc) => {
            const d = this._haversine(loc.latitude, loc.longitude, cur.latitude, cur.longitude)
            this.setData({ nearStore: d <= 200 }, () => this.refreshCta())
          },
          fail: () => this.setData({ nearStore: false }, () => this.refreshCta())
        })
      },
      () => {}
    )
  },
  _haversine(lat1, lng1, lat2, lng2) {
    const toRad = (x) => (x * Math.PI) / 180
    const R = 6371000
    const dLat = toRad(lat2 - lat1)
    const dLng = toRad(lng2 - lng1)
    const a =
      Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) * Math.sin(dLng / 2)
    return 2 * R * Math.asin(Math.sqrt(a))
  },
  loadWrongHint() {
    const last = wx.getStorageSync('lobn_last_open_ts') || 0
    const now = Date.now()
    wx.setStorageSync('lobn_last_open_ts', now)
    if (!app.globalData.isLogin) {
      this.setData({ wrongHint: '' })
      return
    }
    const idle = !last || now - last > 7 * 86400000
    if (!idle) {
      this.setData({ wrongHint: '' })
      return
    }
    bridge.learnDashboard(
      (d) => {
        const n = (d && d.open_wrongs) || 0
        this.setData({ wrongHint: n > 0 ? '还有 ' + n + ' 道错题没复习' : '' })
      },
      () => this.setData({ wrongHint: '' })
    )
  },
  goMineWrongs() {
    wx.switchTab({ url: '/pages/user/user' })
  },
  refreshCta() {
    const next = this.data.next
    const soon = next && next.start_ts && next.start_ts * 1000 - Date.now() < 2 * 3600 * 1000
    let mainMode = 'door'
    if (soon) mainMode = 'countdown'
    else if (this.data.nearStore) mainMode = 'door'
    let ctaLabel = '开门'
    let ctaDisabled = false
    let ctaReason = ''
    let ctaKind = 'open'
    if (mainMode === 'countdown' && !this.data.nearStore && !this.data.permitAllowed) {
      ctaLabel = '查看这场'
      ctaKind = 'view'
    } else if (!this.data.hasGate && !this.data.hasInner) {
      ctaDisabled = true
      ctaReason = '本店未配置门禁'
    }
    this.setData({ mainMode, ctaLabel, ctaDisabled, ctaReason, ctaKind })
  },
  onPrimary() {
    if (this.data.ctaKind === 'view') {
      this.onBook()
      return
    }
    this.onOpenGate()
  }
})
