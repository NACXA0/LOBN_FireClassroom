/**
 * 新云端 API 薄封装（唯一业务入口）。
 */
const http = require('../utils/http')
const app = getApp()

function authHeader() {
  return app.globalData.accessToken || ''
}

function loginWithWxCode(success, fail) {
  wx.login({
    success(res) {
      if (!res.code) {
        fail && fail({ detail: 'wx.login 无 code' })
        return
      }
      http.wechatLogin(res.code, success, fail)
    },
    fail
  })
}

function getClassroom(success, fail) {
  http.request('/api/classroom', '', 'GET', {}, '', '', success, fail)
}

function listRooms(success, fail) {
  http.request('/api/rooms', '', 'GET', {}, '', '', success, fail)
}

function doorStatus(success, fail) {
  http.request('/api/door/status', '', 'GET', {}, '', '', success, fail)
}

function listBookings(success, fail) {
  http.request('/api/bookings', '', 'GET', {}, authHeader(), '', success, fail)
}

function createBooking(startTs, endTs, roomId, success, fail) {
  http.request('/api/bookings', '', 'POST', {
    room_id: roomId || 1,
    start_ts: startTs,
    end_ts: endTs
  }, authHeader(), '提交预约', success, fail)
}

function cancelBooking(bookingId, success, fail) {
  http.request('/api/bookings/' + bookingId, '', 'DELETE', {}, authHeader(), '取消中', success, fail)
}

function requestDoorOpen(success, fail) {
  http.request('/api/door/request', '', 'POST', {}, authHeader(), '请求里门', success, fail)
}

function purchaseMinutes(minutes, key, success, fail) {
  http.request('/api/timecard/purchase', '', 'POST', {
    minutes: minutes,
    idempotency_key: key
  }, authHeader(), '购买中', success, fail)
}

function listPackages(success, fail) {
  http.request('/api/timecard/packages', '', 'GET', {}, '', '', success, fail)
}

function balance(success, fail) {
  http.request('/api/timecard/balance', '', 'GET', {}, authHeader(), '', success, fail)
}

function redeemVoucher(code, success, fail) {
  http.request('/api/marketing/vouchers/redeem', '', 'POST', { code: code }, authHeader(), '核销中', success, fail)
}

function claimCoupon(code, success, fail) {
  http.request('/api/marketing/coupons/claim', '', 'POST', { code: code }, authHeader(), '领取中', success, fail)
}

function enrollFace(filePath, success, fail) {
  wx.uploadFile({
    url: app.globalData.baseUrl + '/api/face/enroll',
    filePath: filePath,
    name: 'file',
    header: { Authorization: 'Bearer ' + authHeader() },
    success(res) {
      try {
        const data = JSON.parse(res.data)
        if (res.statusCode === 200) success(data)
        else fail(data)
      } catch (e) {
        fail({ detail: '响应解析失败' })
      }
    },
    fail
  })
}

function me(success, fail) {
  http.request('/api/auth/me', '', 'GET', {}, authHeader(), '', success, fail)
}

module.exports = {
  loginWithWxCode,
  getClassroom,
  listRooms,
  doorStatus,
  listBookings,
  createBooking,
  cancelBooking,
  requestDoorOpen,
  purchaseMinutes,
  listPackages,
  balance,
  redeemVoucher,
  claimCoupon,
  enrollFace,
  me
}
