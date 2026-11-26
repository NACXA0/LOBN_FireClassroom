/**
 * 访问自建云端 API（Bearer JWT）
 * 登录仅依赖 wx.login code，不采集手机号。
 */
function getAppSafe() {
  try {
    return getApp()
  } catch (e) {
    return null
  }
}

function request(url, urltype, method, data, token, message, successBack, failBack) {
  const app = getAppSafe()
  if (message != '') {
    wx.showLoading({ mask: true, title: message })
  }
  const base = (app && app.globalData && app.globalData.baseUrl) || ''
  const atempurl = base + url
  const aheadertoken = token || (app && app.globalData && app.globalData.accessToken) || ''

  wx.request({
    url: atempurl,
    data: data,
    header: {
      'Content-Type': 'application/json',
      Authorization: aheadertoken ? 'Bearer ' + aheadertoken : ''
    },
    method: method,
    // 弱网勿无限挂起；超时走 fail，页面保留缓存
    timeout: 8000,
    success: function (res) {
      if (res.statusCode == 200) {
        successBack(res.data)
      } else if (res.statusCode == 401) {
        if (app && app.globalData) {
          app.globalData.isLogin = false
          app.globalData.accessToken = ''
        }
        try {
          const loginGate = require('./login_gate')
          loginGate.open()
        } catch (e) {
          wx.navigateTo({ url: '/packageUser/login/login' })
        }
        failBack(res.data || { detail: '未登录' })
      } else {
        failBack(res.data || { detail: '请求失败' })
      }
      if (message != '') {
        setTimeout(function () {
          wx.hideLoading()
        }, 500)
      }
    },
    fail: function (err) {
      if (message != '') {
        setTimeout(function () {
          wx.hideLoading()
        }, 500)
      }
      failBack(err)
    }
  })
}

function wechatLogin(code, successBack, failBack) {
  let invite = ''
  try {
    invite = wx.getStorageSync('pendingInviteCode') || ''
  } catch (e) {}
  request(
    '/api/auth/wechat',
    '',
    'POST',
    { code: code, invite_code: invite || '' },
    '',
    '',
    function (data) {
      const app = getAppSafe()
      if (app && app.globalData) {
        app.globalData.accessToken = data.access_token
        app.globalData.refreshToken = data.refresh_token
        app.globalData.isLogin = true
      }
      wx.setStorageSync('accessToken', data.access_token)
      wx.setStorageSync('refreshToken', data.refresh_token)
      try {
        if (invite) wx.removeStorageSync('pendingInviteCode')
      } catch (e) {}
      successBack(data)
    },
    failBack
  )
}

module.exports = {
  request: request,
  wechatLogin: wechatLogin
}
