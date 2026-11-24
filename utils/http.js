/**
 * 访问自建云端 API（Bearer JWT，无 tenant-id）
 */
var app = getApp();

function request(url, urltype, method, data, token, message, successBack, failBack) {
  if (message != "") {
    wx.showLoading({ mask: true, title: message })
  }
  var atempurl = app.globalData.baseUrl + url;
  var aheadertoken = token || app.globalData.accessToken || "";

  wx.request({
    url: atempurl,
    data: data,
    header: {
      'Content-Type': 'application/json',
      'Authorization': aheadertoken ? ('Bearer ' + aheadertoken) : ''
    },
    method: method,
    success: function (res) {
      if (res.statusCode == 200) {
        successBack(res.data)
      } else if (res.statusCode == 401) {
        wx.navigateTo({ url: '/pages/login/login' })
        failBack(res.data || { detail: '未登录' })
      } else {
        failBack(res.data || { detail: '请求失败' })
      }
      if (message != "") {
        setTimeout(function () { wx.hideLoading() }, 500)
      }
    },
    fail: function (err) {
      if (message != "") {
        setTimeout(function () { wx.hideLoading() }, 500)
      }
      failBack(err)
    }
  })
}

function wechatLogin(code, successBack, failBack) {
  request('/api/auth/wechat', '', 'POST', { code: code }, '', '登录中', function (data) {
    app.globalData.accessToken = data.access_token;
    app.globalData.refreshToken = data.refresh_token;
    app.globalData.isLogin = true;
    wx.setStorageSync('accessToken', data.access_token);
    wx.setStorageSync('refreshToken', data.refresh_token);
    successBack(data);
  }, failBack);
}

module.exports = {
  request: request,
  wechatLogin: wechatLogin,
}
