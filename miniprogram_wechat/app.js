// app.js — 消防教室（微信登录；主包服务开大门）
const bridge = require('./utils/api')
const cache = require('./utils/cache')

App({
  globalData: {
    baseUrl: 'https://fireclassroom.aleedu.com',
    appName: '消防教室',
    sysinfo: {},
    systemInfo: '',
    Version: '2.2.0',
    accessToken: '',
    refreshToken: '',
    isLogin: false,
    isIpx: false,
    isIos: false,
    userProfile: null,
    subpackagePreloaded: false
  },
  onLaunch() {
    const _this = this
    try {
      this.globalData.sysinfo = wx.getSystemInfoSync()
    } catch (e) {}

    const override = wx.getStorageSync('baseUrl')
    if (override) this.globalData.baseUrl = override

    const access = wx.getStorageSync('accessToken')
    const refresh = wx.getStorageSync('refreshToken')
    if (access) {
      this.globalData.accessToken = access
      this.globalData.refreshToken = refresh || ''
      this.globalData.isLogin = true
    }

    this.ensureSession()

    const updateManager = wx.getUpdateManager()
    updateManager.onUpdateReady(function () {
      wx.showModal({
        title: '更新提示',
        content: '检测到新版本，需要重启小程序完成更新',
        showCancel: false,
        success() {
          updateManager.applyUpdate()
        }
      })
    })

    this.checkIsIPhoneX()
    wx.getSystemInfo({
      success(res) {
        _this.globalData.systemInfo = res
        if ((res.system || '').indexOf('iOS') > -1) {
          _this.globalData.isIos = true
        }
      }
    })
  },
  ensureSession(cb) {
    if (this.globalData.isLogin && this.globalData.accessToken) {
      bridge.me(
        (u) => {
          this.globalData.userProfile = u
          if (u && u.id) {
            cache.userSet(u.id, 'profile', {
              nickname: u.nickname,
              avatar_url: u.avatar_url,
              face_status: u.face_status
            })
          }
          cb && cb(true)
        },
        () => {
          this._silentLogin(cb)
        }
      )
      return
    }
    this._silentLogin(cb)
  },
  _silentLogin(cb) {
    bridge.loginWithWxCode(
      () => {
        bridge.me(
          (u) => {
            this.globalData.userProfile = u
            cb && cb(true)
          },
          () => cb && cb(true)
        )
      },
      () => cb && cb(false)
    )
  },
  requireLogin(done) {
    if (this.globalData.isLogin) {
      done && done(true)
      return
    }
    this.ensureSession((ok) => {
      if (ok && this.globalData.isLogin) {
        done && done(true)
        return
      }
      wx.navigateTo({ url: '/packageUser/login/login' })
      done && done(false)
    })
  },
  logoutLocal() {
    this.globalData.accessToken = ''
    this.globalData.refreshToken = ''
    this.globalData.isLogin = false
    this.globalData.userProfile = null
    wx.removeStorageSync('accessToken')
    wx.removeStorageSync('refreshToken')
    cache.clearUserCaches()
  },
  /** 大门状态回来后再预载常用分包，不挡首屏 */
  preloadExtra() {
    if (this.globalData.subpackagePreloaded) return
    this.globalData.subpackagePreloaded = true
    if (typeof wx.preloadSubpackage !== 'function') return
    ;['booking', 'userExtra', 'shop', 'learnExtra'].forEach((name) => {
      wx.preloadSubpackage({ name, fail() {} })
    })
  },
  checkIsIPhoneX() {
    try {
      const res = wx.getSystemInfoSync()
      this.globalData.isIpx = (res.safeArea && res.safeArea.top > 20) || false
    } catch (e) {
      this.globalData.isIpx = false
    }
  }
})
