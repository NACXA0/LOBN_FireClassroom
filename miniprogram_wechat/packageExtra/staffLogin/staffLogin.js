/**
 * 店员登录：wx.login；未绑定才 getPhoneNumber。
 * 可选 ticket：后台扫码登录码，登录成功后写回云端票据。
 */
const http = require('../../utils/http')

Page({
  data: {
    busy: false,
    needPhone: false,
    ticketId: '',
    message: '正在校验店员身份…',
    error: '',
    done: false,
    actor: ''
  },
  onLoad(query) {
    const ticketId = (query && (query.ticket || query.ticket_id || query.scene)) || ''
    this.setData({ ticketId: String(ticketId || '') })
    this.tryLogin()
  },
  tryLogin() {
    if (this.data.busy) return
    this.setData({ busy: true, error: '', message: '微信登录中…' })
    wx.login({
      success: (res) => {
        if (!res.code) {
          this.setData({ busy: false, error: 'wx.login 失败' })
          return
        }
        this._postLogin(res.code, '')
      },
      fail: () => this.setData({ busy: false, error: 'wx.login 失败' })
    })
  },
  onGetPhone(e) {
    const code = e && e.detail && e.detail.code
    if (!code) {
      this.setData({ error: '未授权手机号' })
      return
    }
    this.setData({ busy: true, error: '' })
    wx.login({
      success: (res) => {
        if (!res.code) {
          this.setData({ busy: false, error: 'wx.login 失败' })
          return
        }
        this._postLogin(res.code, code)
      },
      fail: () => this.setData({ busy: false, error: 'wx.login 失败' })
    })
  },
  _postLogin(jsCode, phoneCode) {
    http.request(
      '/api/admin/wx-login',
      '',
      'POST',
      {
        code: jsCode,
        phone_code: phoneCode || '',
        ticket_id: this.data.ticketId || ''
      },
      '',
      '',
      (data) => {
        if (data && data.need_phone) {
          this.setData({
            busy: false,
            needPhone: true,
            message: '首次登录请授权手机号（需已由管理员许可）'
          })
          return
        }
        if (data && data.access_token) {
          wx.setStorageSync('staffAccessToken', data.access_token)
          this.setData({
            busy: false,
            done: true,
            needPhone: false,
            actor: data.actor || '',
            message: this.data.ticketId ? '已登录，可返回电脑后台' : '店员登录成功'
          })
          return
        }
        this.setData({ busy: false, error: (data && data.message) || '登录失败' })
      },
      (err) => {
        this.setData({
          busy: false,
          error: (err && err.detail) || '登录失败'
        })
      }
    )
  }
})
