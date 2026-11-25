const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const app = getApp()

const FACE_LABEL = {
  none: '未录入',
  pending: '审核中',
  accepted: '已通过',
  rejected: '未通过'
}

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

Page({
  data: {
    isLogin: false,
    nickname: '',
    avatar: '',
    faceLabel: '',
    sessionRemaining: 0,
    subLabel: '未订阅',
    packLabel: '未开通',
    showWifi: false,
    showService: false,
    showRank: false,
    showPoints: false,
    pointsBalance: 0
  },
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 2 })
    }
    this.loadFeatures()
    this.refresh()
  },
  loadFeatures() {
    const cached = cache.pubGet('features')
    if (cached && cached.data) this._applyFeatures(cached.data)
    bridge.siteFeatures(
      (f) => {
        cache.pubSet('features', f, Date.now() + 60 * 1000)
        this._applyFeatures(f)
      },
      () => {}
    )
  },
  _applyFeatures(f) {
    const showPoints = !!f.points_enabled
    this.setData({
      showWifi: !!(f.wifi && f.wifi.show),
      showService: !!(f.service && f.service.show),
      showRank: !!f.rank_enabled,
      showPoints
    })
    if (showPoints && this.data.isLogin) {
      bridge.pointsMe(
        (p) => this.setData({ pointsBalance: (p && p.balance) || 0 }),
        () => {}
      )
    }
  },
  refresh() {
    const logged = !!app.globalData.isLogin
    this.setData({ isLogin: logged })
    if (!logged) {
      app.ensureSession((ok) => {
        if (ok && app.globalData.isLogin) this.refresh()
      })
      return
    }
    const uid = (app.globalData.userProfile && app.globalData.userProfile.id) || 0
    const cached = cache.userGet(uid, 'profile')
    if (cached && cached.data) {
      const u = cached.data
      this.setData({
        nickname: u.nickname || '微信用户',
        avatar: u.avatar_url || '',
        faceLabel: FACE_LABEL[u.face_status] || '未录入'
      })
    }
    bridge.me(
      (u) => {
        this.setData({
          nickname: u.nickname || '微信用户',
          avatar: u.avatar_url || '',
          faceLabel: FACE_LABEL[u.face_status] || u.face_status || '未录入'
        })
        app.globalData.userProfile = u
        if (u && u.id) {
          cache.userSet(u.id, 'profile', {
            nickname: u.nickname,
            avatar_url: u.avatar_url,
            face_status: u.face_status
          })
        }
      },
      () => {}
    )
    bridge.shopMe(
      (s) => {
        let subLabel = '未订阅'
        if (s.subscription_active && s.subscription_expire_ts) {
          const d = new Date(s.subscription_expire_ts * 1000)
          subLabel = '至 ' + d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate())
        }
        let packLabel = '未开通'
        if (s.course_pack_active && s.course_pack_expire_ts) {
          const d = new Date(s.course_pack_expire_ts * 1000)
          packLabel = '至 ' + d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate())
        }
        this.setData({
          sessionRemaining: s.session_remaining || 0,
          subLabel,
          packLabel
        })
      },
      () => {}
    )
    if (this.data.showPoints) {
      bridge.pointsMe(
        (p) => this.setData({ pointsBalance: (p && p.balance) || 0 }),
        () => {}
      )
    }
  },
  goLogin() {
    wx.navigateTo({ url: '/packageUser/login/login' })
  },
  goFace() {
    wx.navigateTo({ url: '/packageUser/faceEnroll/faceEnroll' })
  },
  goShop() {
    wx.navigateTo({ url: '/packageShop/shop/shop' })
  },
  goLearn() {
    wx.switchTab({ url: '/pages/learn/learn' })
  },
  goOrders() {
    wx.navigateTo({ url: '/packageUser/orders/orders' })
  },
  goRedeem() {
    wx.navigateTo({ url: '/packageShop/tuangou/tuangou' })
  },
  goWifi() {
    wx.navigateTo({ url: '/packageUser/wifi/wifi' })
  },
  goService() {
    wx.navigateTo({ url: '/packageUser/service/service' })
  },
  goGuide() {
    wx.navigateTo({ url: '/packageUser/guide/guide' })
  },
  goRank() {
    wx.navigateTo({ url: '/packageUser/rank/rank' })
  },
  goPoints() {
    wx.navigateTo({ url: '/packageUser/points/points' })
  },
  onChooseAvatar(e) {
    const url = e.detail && e.detail.avatarUrl
    if (!url) return
    this.setData({ avatar: url })
    bridge.updateProfile(
      { avatar_url: url },
      (u) => {
        this.setData({ avatar: u.avatar_url || url })
        wx.showToast({ title: '头像已更新' })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '保存失败', icon: 'none' })
    )
  },
  onNicknameBlur(e) {
    const nickname = ((e.detail && e.detail.value) || '').trim()
    if (!nickname || nickname === this.data.nickname) return
    bridge.updateProfile(
      { nickname },
      (u) => {
        this.setData({ nickname: u.nickname || nickname })
        wx.showToast({ title: '昵称已更新' })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '保存失败', icon: 'none' })
    )
  },
  logout() {
    wx.showModal({
      title: '退出登录',
      content: '确定退出当前微信登录？',
      success: (res) => {
        if (!res.confirm) return
        app.logoutLocal()
        this.setData({
          isLogin: false,
          nickname: '',
          avatar: '',
          sessionRemaining: 0,
          subLabel: '未订阅',
          packLabel: '未开通',
          faceLabel: '',
          pointsBalance: 0
        })
      }
    })
  }
})
