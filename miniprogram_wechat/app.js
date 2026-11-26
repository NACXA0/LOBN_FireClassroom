// app.js — 消防教室（微信登录；主包服务开大门）
const bridge = require('./utils/api')
const cache = require('./utils/cache')
const appConfig = require('./utils/config').load()

App({
  globalData: {
    baseUrl: appConfig.baseUrl,
    appName: appConfig.appName,
    isProd: appConfig.isProd,
    is_prod: appConfig.isProd,
    mediaPublicBase: appConfig.mediaPublicBase,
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
  onLaunch(options) {
    const _this = this
    try {
      this.globalData.sysinfo = wx.getSystemInfoSync()
    } catch (e) {}

    // 邀请码：启动参数或扫码 query
    try {
      const q = (options && options.query) || {}
      const invite = (q.invite || q.invite_code || '').toString().trim().toUpperCase()
      if (invite) wx.setStorageSync('pendingInviteCode', invite)
    } catch (e) {}

    // 配置已在 load() 中按 is_prod 处理 baseUrl / override
    this.globalData.baseUrl = appConfig.baseUrl
    this.globalData.isProd = appConfig.isProd
    this.globalData.is_prod = appConfig.isProd
    this.globalData.appName = appConfig.appName
    this.globalData.mediaPublicBase = appConfig.mediaPublicBase

    if (!appConfig.isProd) {
      console.info('[配置] 开发模式 is_prod=false →', appConfig.baseUrl)
    }

    const access = wx.getStorageSync('accessToken')
    const refresh = wx.getStorageSync('refreshToken')
    if (access) {
      this.globalData.accessToken = access
      this.globalData.refreshToken = refresh || ''
      this.globalData.isLogin = true
      // 已有本地会话才静默续期；新用户不自动登录，等用户勾选协议
      this.ensureSession()
    }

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
    // 无本地 token 不静默登录（需用户勾选协议后走 requireLogin）
    if (!this.globalData.accessToken) {
      cb && cb(false)
      return
    }
    bridge.me(
      (u) => {
        this.globalData.isLogin = true
        this.globalData.userProfile = u
        if (u && u.id) {
          cache.userSet(u.id, 'profile', {
            nickname: u.nickname,
            need_nickname: u.need_nickname,
            face_status: u.face_status
          })
        }
        cb && cb(true)
      },
      () => {
        this._silentRenew(cb)
      }
    )
  },
  _silentRenew(cb) {
    // 仅续期已有会话，不用于新用户首次登录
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
      () => {
        this.logoutLocal()
        cb && cb(false)
      }
    )
  },
  requireLogin(done) {
    const loginGate = require('./utils/login_gate')
    if (this.globalData.isLogin && this.globalData.accessToken) {
      done && done(true)
      return
    }
    // 有本地 token 时先试续期；否则直接打开登录抽屉（需勾选协议）
    if (this.globalData.accessToken) {
      this.ensureSession((ok) => {
        if (ok && this.globalData.isLogin) {
          done && done(true)
          return
        }
        loginGate.open(done)
      })
      return
    }
    loginGate.open(done)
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
