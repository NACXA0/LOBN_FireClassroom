/**
 * 扫管理端小程序码进入。
 * 已绑定 openid → 静默登录；首次 → 引导授权手机号并写入账号后绑定。
 * 微信要求 getPhoneNumber 必须由用户点击按钮，无法完全无感调用。
 */
const http = require('../../utils/http')

function sceneTicket(query) {
  if (!query) return ''
  const direct = query.ticket || query.ticket_id
  if (direct) return String(direct)
  if (!query.scene) return ''
  try {
    return decodeURIComponent(String(query.scene))
  } catch (e) {
    return String(query.scene)
  }
}

Page({
  data: {
    busy: false,
    needPhone: false,
    ticketId: '',
    message: '登录中…',
    error: '',
    done: false
  },
  onLoad(query) {
    this.setData({ ticketId: sceneTicket(query) })
    this.tryLogin()
  },
  tryLogin() {
    if (this.data.busy) return
    this.setData({ busy: true, error: '', message: '登录中…', needPhone: false })
    wx.login({
      success: (res) => {
        if (!res.code) {
          this.setData({ busy: false, error: '登录失败', message: '' })
          return
        }
        this._postLogin(res.code, '')
      },
      fail: () => this.setData({ busy: false, error: '登录失败', message: '' })
    })
  },
  onGetPhone(e) {
    const detail = (e && e.detail) || {}
    const code = detail.code
    if (!code) {
      this.setData({
        error: detail.errMsg && detail.errMsg.indexOf('deny') >= 0 ? '需要授权手机号才能完成首次登录' : '授权失败',
        busy: false
      })
      return
    }
    this.setData({ busy: true, error: '', message: '登录中…' })
    wx.login({
      success: (res) => {
        if (!res.code) {
          this.setData({ busy: false, error: '登录失败', message: '' })
          return
        }
        this._postLogin(res.code, code)
      },
      fail: () => this.setData({ busy: false, error: '登录失败', message: '' })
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
          // 首次：立刻展示授权按钮（微信政策需用户点击一次）
          this.setData({
            busy: false,
            needPhone: true,
            message: '首次登录请授权手机号',
            error: ''
          })
          return
        }
        if (data && data.access_token) {
          wx.setStorageSync('staffAccessToken', data.access_token)
          this.setData({
            busy: false,
            done: true,
            needPhone: false,
            message: '',
            error: ''
          })
          return
        }
        this.setData({
          busy: false,
          needPhone: false,
          message: '',
          error: (data && data.message) || '未授权，请联系管理员'
        })
      },
      (err) => {
        this.setData({
          busy: false,
          needPhone: false,
          message: '',
          error: (err && err.detail) || '未授权，请联系管理员'
        })
      }
    )
  }
})
