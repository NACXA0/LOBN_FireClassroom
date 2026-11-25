/**
 * 全局登录抽屉闸门：页面挂载 login-drawer 后订阅；
 * requireLogin 打开抽屉，登录成功回调 pending。
 */
const listeners = []
let pending = null
let visible = false

function subscribe(fn) {
  listeners.push(fn)
  if (visible) fn(true)
  return function unsubscribe() {
    const i = listeners.indexOf(fn)
    if (i >= 0) listeners.splice(i, 1)
  }
}

function _setTabBar(hidden) {
  try {
    if (hidden) wx.hideTabBar({ animation: false })
    else wx.showTabBar({ animation: false })
  } catch (e) {}
  // 自定义 tabBar 再藏一层，避免部分机型 hideTabBar 无效
  try {
    const pages = getCurrentPages()
    const cur = pages && pages[pages.length - 1]
    if (cur && typeof cur.getTabBar === 'function') {
      const bar = cur.getTabBar()
      if (bar) bar.setData({ hidden: !!hidden })
    }
  } catch (e) {}
}

function _emit(show) {
  visible = show
  _setTabBar(!!show)
  listeners.slice().forEach((fn) => {
    try {
      fn(show)
    } catch (e) {}
  })
}

function open(done) {
  const app = getApp()
  if (app && app.globalData && app.globalData.isLogin && app.globalData.accessToken) {
    done && done(true)
    return
  }
  pending = done || null
  if (listeners.length) {
    _emit(true)
    return
  }
  // 无挂载抽屉的页面：回落到登录页（同样 drawer 样式）
  wx.navigateTo({
    url: '/packageUser/login/login',
    fail() {
      done && done(false)
      pending = null
    }
  })
}

function close(ok) {
  _emit(false)
  const cb = pending
  pending = null
  if (cb) cb(!!ok)
}

function isOpen() {
  return visible
}

module.exports = {
  subscribe,
  open,
  close,
  isOpen
}
