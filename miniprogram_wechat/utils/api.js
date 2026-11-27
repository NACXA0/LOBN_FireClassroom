/**
 * 云端 API 薄封装（主包；分包页面也可 require）。
 */
const http = require('./http')
const storeCtx = require('./store_ctx')

function app() {
  return getApp()
}

function authHeader() {
  return (app().globalData && app().globalData.accessToken) || ''
}

function storeQs(extra) {
  const id = storeCtx.getSelectedId()
  const parts = []
  if (id) parts.push('store_id=' + id)
  if (extra) parts.push(extra.replace(/^\?/, ''))
  return parts.length ? '?' + parts.join('&') : ''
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
  http.request('/api/classroom' + storeQs(), '', 'GET', {}, '', '', success, fail)
}

function listRooms(success, fail) {
  http.request('/api/rooms', '', 'GET', {}, '', '', success, fail)
}

function doorStatus(success, fail) {
  http.request('/api/door/status' + storeQs(), '', 'GET', {}, '', '', success, fail)
}

/** 当前开门许可（可缓存至 window_end） */
function doorPermit(success, fail) {
  http.request('/api/door/permit' + storeQs(), '', 'GET', {}, authHeader(), '', success, fail)
}

function getBookingPolicy(success, fail) {
  http.request('/api/booking-policy', '', 'GET', {}, '', '', success, fail)
}

function getDoorRequest(requestId, success, fail) {
  http.request('/api/door/requests/' + requestId, '', 'GET', {}, authHeader(), '', success, fail)
}

function listBookings(success, fail) {
  http.request('/api/bookings', '', 'GET', {}, authHeader(), '', success, fail)
}

function requestInvoice(orderId, title, taxNo, email, success, fail) {
  http.request(
    '/api/bookings/invoice',
    '',
    'POST',
    {
      order_id: orderId,
      title: title || '',
      tax_no: taxNo || '',
      email: email || ''
    },
    authHeader(),
    '提交开票',
    success,
    fail
  )
}

function createBooking(startTs, endTs, roomId, success, fail, acceptedSubscribeKeys) {
  // 教室自助预约已下线（410）→ 引导约课
  http.request(
    '/api/bookings',
    '',
    'POST',
    {
      room_id: roomId || 1,
      store_id: storeCtx.getSelectedId() || null,
      start_ts: startTs,
      end_ts: endTs,
      accepted_subscribe_keys: acceptedSubscribeKeys || []
    },
    authHeader(),
    '提交预约',
    success,
    fail
  )
}

function listCourseSessions(success, fail) {
  http.request('/api/course-sessions' + storeQs(), '', 'GET', {}, '', '', success, fail)
}

function getCourseSession(id, success, fail) {
  http.request('/api/course-sessions/' + id, '', 'GET', {}, '', '', success, fail)
}

function enrollCourseSession(id, success, fail) {
  http.request(
    '/api/course-sessions/' + id + '/enroll',
    '',
    'POST',
    {},
    authHeader(),
    '报名中',
    success,
    fail
  )
}

function getTeacher(id, success, fail) {
  http.request('/api/teachers/' + id, '', 'GET', {}, '', '', success, fail)
}

function listHandouts(success, fail) {
  http.request('/api/handouts' + storeQs(), '', 'GET', {}, authHeader(), '', success, fail)
}

function getHandout(id, token, success, fail) {
  const extra = token ? 'token=' + encodeURIComponent(token) : ''
  http.request(
    '/api/handouts/' + id + storeQs(extra),
    '',
    'GET',
    {},
    authHeader(),
    '',
    success,
    fail
  )
}

function openChatThread(payload, success, fail) {
  http.request('/api/chat/threads', '', 'POST', payload || {}, authHeader(), '', success, fail)
}

function listChatMessages(threadId, success, fail) {
  http.request(
    '/api/chat/threads/' + threadId + '/messages',
    '',
    'GET',
    {},
    authHeader(),
    '',
    success,
    fail
  )
}

function postChatMessage(threadId, body, success, fail) {
  http.request(
    '/api/chat/threads/' + threadId + '/messages',
    '',
    'POST',
    { body: body || '' },
    authHeader(),
    '',
    success,
    fail
  )
}

function teacherBoard(success, fail) {
  http.request('/api/teachers/board' + storeQs(), '', 'GET', {}, '', '', success, fail)
}

function teacherWeek(fromTs, success, fail) {
  const extra = fromTs ? 'from_ts=' + encodeURIComponent(fromTs) : ''
  http.request('/api/teachers/week' + storeQs(extra), '', 'GET', {}, '', '', success, fail)
}

function cancelBooking(bookingId, success, fail) {
  http.request('/api/bookings/' + bookingId, '', 'DELETE', {}, authHeader(), '取消中', success, fail)
}

/** target: gate|inner，缺省大门。不缓存放行结果；不弹全局 Loading（由页面控制）。 */
function requestDoorOpen(target, success, fail) {
  const tgt = target === 'inner' ? 'inner' : 'gate'
  const sid = storeCtx.getSelectedId()
  http.request(
    '/api/door/request',
    '',
    'POST',
    { target: tgt, store_id: sid || null },
    authHeader(),
    '',
    success,
    fail
  )
}

function siteFeatures(success, fail) {
  http.request('/api/site/features' + storeQs(), '', 'GET', {}, '', '', success, fail)
}

function listProducts(success, fail) {
  http.request('/api/shop/products', '', 'GET', {}, '', '', success, fail)
}

function shopOrder(productId, key, success, fail) {
  http.request(
    '/api/shop/orders',
    '',
    'POST',
    { product_id: productId, idempotency_key: key },
    authHeader(),
    '',
    success,
    fail
  )
}

function shopPay(orderId, success, fail) {
  http.request('/api/shop/orders/' + orderId + '/pay', '', 'POST', {}, authHeader(), '', success, fail)
}

function listShopOrders(success, fail) {
  http.request('/api/shop/orders', '', 'GET', {}, authHeader(), '', success, fail)
}

function applyShopRefund(orderId, reason, success, fail) {
  http.request(
    '/api/shop/orders/' + orderId + '/refund',
    '',
    'POST',
    { reason: reason || '' },
    authHeader(),
    '提交中',
    success,
    fail
  )
}

function claimCampaign(code, success, fail) {
  http.request(
    '/api/marketing/campaigns/claim',
    '',
    'POST',
    { code: code },
    authHeader(),
    '领取中',
    success,
    fail
  )
}

function requestPaymentParams(payParams, success, fail) {
  const p = payParams || {}
  if (p.simulated || p.paySign === 'SIMULATE') {
    success && success({ simulated: true })
    return
  }
  wx.requestPayment({
    timeStamp: p.timeStamp,
    nonceStr: p.nonceStr,
    package: p.package,
    signType: p.signType || 'RSA',
    paySign: p.paySign,
    success,
    fail
  })
}

function shopMe(success, fail) {
  http.request('/api/shop/me', '', 'GET', {}, authHeader(), '', success, fail)
}

function rankList(success, fail) {
  http.request('/api/rank', '', 'GET', {}, authHeader(), '', success, fail)
}

function pointsMe(success, fail) {
  http.request('/api/points/me', '', 'GET', {}, authHeader(), '', success, fail)
}

function printJob(bookingId, success, fail) {
  http.request('/api/print/jobs', '', 'POST', { booking_id: bookingId }, authHeader(), '', success, fail)
}

function redeemVoucher(code, success, fail) {
  // 自建券已下线 → 活动券码领取
  claimCampaign(code, success, fail)
}

function enrollFace(filePath, success, fail) {
  wx.uploadFile({
    url: app().globalData.baseUrl + '/api/face/enroll',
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

function faceSessionStart(success, fail) {
  http.request('/api/face/session/start', '', 'POST', {}, authHeader(), '开始采集', success, fail)
}

function faceSessionFrame(sessionId, filePath, success, fail) {
  wx.uploadFile({
    url: app().globalData.baseUrl + '/api/face/session/' + sessionId + '/frame',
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

function faceSessionCancel(sessionId, success, fail) {
  http.request(
    '/api/face/session/' + sessionId + '/cancel',
    '',
    'POST',
    {},
    authHeader(),
    '',
    success || function () {},
    fail || function () {}
  )
}

function me(success, fail) {
  http.request('/api/auth/me', '', 'GET', {}, authHeader(), '', success, fail)
}

function updateProfile(payload, success, fail) {
  http.request('/api/auth/profile', '', 'PATCH', payload || {}, authHeader(), '保存中', success, fail)
}

function mediaUrl(path) {
  if (!path) return ''
  if (/^https?:\/\//i.test(path)) return path
  const g = app().globalData || {}
  const cdn = (g.mediaPublicBase || '').replace(/\/$/, '')
  const base = (cdn || g.baseUrl || '').replace(/\/$/, '')
  return path.charAt(0) === '/' ? base + path : base + '/' + path
}

function listStores(success, fail) {
  const cur = storeCtx.getSelectedId()
  const q = cur ? '?current=' + cur : ''
  http.request('/api/site/stores' + q, '', 'GET', {}, '', '', success, fail)
}

function learnCourses(success, fail) {
  http.request('/api/learn/courses', '', 'GET', {}, authHeader(), '', success, fail)
}

function learnCourse(id, success, fail) {
  http.request('/api/learn/courses/' + id, '', 'GET', {}, authHeader(), '', success, fail)
}

function learnOpenMaterial(id, success, fail) {
  http.request('/api/learn/materials/' + id + '/open', '', 'GET', {}, authHeader(), '', success, fail)
}

function learnQuizzes(success, fail) {
  http.request('/api/learn/quizzes', '', 'GET', {}, authHeader(), '', success, fail)
}

function learnQuiz(id, success, fail) {
  http.request('/api/learn/quizzes/' + id, '', 'GET', {}, authHeader(), '加载中', success, fail)
}

function learnSubmit(id, answers, success, fail) {
  http.request(
    '/api/learn/quizzes/' + id + '/submit',
    '',
    'POST',
    { answers: answers },
    authHeader(),
    '交卷中',
    success,
    fail
  )
}

function learnDashboard(success, fail) {
  http.request('/api/learn/dashboard', '', 'GET', {}, authHeader(), '', success, fail)
}

function learnWrongs(success, fail) {
  http.request('/api/learn/wrongs', '', 'GET', {}, authHeader(), '', success, fail)
}

function learnWrongNote(questionId, note, success, fail) {
  http.request(
    '/api/learn/wrongs/' + questionId + '/note',
    '',
    'POST',
    { note: note || '' },
    authHeader(),
    '保存中',
    success,
    fail
  )
}

function learnWeekly(success, fail) {
  http.request('/api/learn/weekly', '', 'GET', {}, authHeader(), '', success, fail)
}

function classroomNow(success, fail) {
  http.request('/api/classroom/now' + storeQs(), '', 'GET', {}, authHeader(), '', success, fail)
}

function classroomCheckIn(bookingId, success, fail) {
  const sid = storeCtx.getSelectedId()
  http.request(
    '/api/classroom/check-in',
    '',
    'POST',
    { booking_id: bookingId || null, store_id: sid || null },
    authHeader(),
    '',
    success,
    fail
  )
}

function trackEvent(tab, event, successFlag, detail) {
  http.request(
    '/api/events',
    '',
    'POST',
    {
      tab: tab || '',
      event: event || '',
      success: !!successFlag,
      detail: detail || ''
    },
    authHeader(),
    '',
    function () {},
    function () {}
  )
}

module.exports = {
  loginWithWxCode,
  getClassroom,
  listRooms,
  doorStatus,
  doorPermit,
  getBookingPolicy,
  getDoorRequest,
  listBookings,
  createBooking,
  cancelBooking,
  listCourseSessions,
  getCourseSession,
  enrollCourseSession,
  getTeacher,
  listHandouts,
  getHandout,
  openChatThread,
  listChatMessages,
  postChatMessage,
  requestDoorOpen,
  requestInvoice,
  siteFeatures,
  listProducts,
  shopOrder,
  shopPay,
  listShopOrders,
  applyShopRefund,
  claimCampaign,
  requestPaymentParams,
  shopMe,
  rankList,
  pointsMe,
  printJob,
  redeemVoucher,
  enrollFace,
  faceSessionStart,
  faceSessionFrame,
  faceSessionCancel,
  me,
  updateProfile,
  teacherBoard,
  teacherWeek,
  mediaUrl,
  listStores,
  learnCourses,
  learnCourse,
  learnOpenMaterial,
  learnQuizzes,
  learnQuiz,
  learnSubmit,
  learnDashboard,
  learnWrongs,
  learnWrongNote,
  learnWeekly,
  classroomNow,
  classroomCheckIn,
  trackEvent
}
