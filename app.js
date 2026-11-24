// app.js — 消防教室（仅新云端）
App({
  globalData: {
    baseUrl: "https://fireclassroom.aleedu.com",
    appName: "消防教室",
    sysinfo: {},
    systemInfo: '',
    Version: "2.0.0",
    accessToken: "",
    refreshToken: "",
    isLogin: false,
    isIpx: false,
    isIos: false,
    simulatePaymentHint: false,
  },
  onLaunch() {
    var _this = this
    _this.globalData.sysinfo = wx.getSystemInfoSync()
    // 本地调试可改 storage：wx.setStorageSync('baseUrl', 'http://127.0.0.1:8900')
    const override = wx.getStorageSync('baseUrl')
    if (override) this.globalData.baseUrl = override
    const access = wx.getStorageSync('accessToken');
    const refresh = wx.getStorageSync('refreshToken');
    if (access) {
      this.globalData.accessToken = access;
      this.globalData.refreshToken = refresh || "";
      this.globalData.isLogin = true;
    }
    const updateManager = wx.getUpdateManager()
    updateManager.onUpdateReady(function () {
      wx.showModal({
        title: '更新提示',
        content: '检测到新版本，需要重启小程序完成更新',
        showCancel: false,
        success: function () {
          updateManager.applyUpdate();
        }
      })
    })
    this.checkIsIPhoneX();
    wx.getSystemInfo({
      success: function (res) {
        _this.globalData.systemInfo = res
        if (res.system.indexOf('iOS') > -1) {
          _this.globalData.isIos = true
        }
      }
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
