const bridge = require('../../utils/api')
const cache = require('../../utils/cache')

Page({
  data: { ssid: '', password: '', connectEnabled: false, error: '' },
  onShow() {
    const cached = cache.pubGet('features')
    if (cached && cached.data && cached.data.wifi) this._apply(cached.data.wifi)
    bridge.siteFeatures(
      (f) => {
        cache.pubSet('features', f, Date.now() + 60 * 1000)
        this._apply(f.wifi || {})
      },
      () => {
        if (!this.data.ssid) this.setData({ error: '网络不好，请稍后' })
      }
    )
  },
  _apply(wifi) {
    this.setData({
      ssid: wifi.ssid || '',
      password: wifi.password || '',
      connectEnabled: !!wifi.connect_enabled,
      error: ''
    })
  },
  copySsid() {
    if (!this.data.ssid) return
    wx.setClipboardData({ data: this.data.ssid })
  },
  copyPwd() {
    if (!this.data.password) return
    wx.setClipboardData({ data: this.data.password })
  },
  onConnect() {
    const { ssid, password } = this.data
    if (!ssid) return
    this.setData({ error: '' })
    wx.startWifi({
      success: () => {
        wx.connectWifi({
          SSID: ssid,
          password: password || '',
          success: () => wx.showToast({ title: '已连接' }),
          fail: (err) => {
            this.setData({
              error: (err && err.errMsg) || '连接失败，可复制密码手动连'
            })
          }
        })
      },
      fail: () => this.setData({ error: '无法启动 Wi-Fi，请手动连接' })
    })
  }
})
