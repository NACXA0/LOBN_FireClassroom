/**
 * 自定义顶栏几何：只来自胶囊，禁止魔法数。
 * 返回热区 ≥ 88rpx，与胶囊同顶、左边距镜像。
 */
function getNavLayout() {
  let menu = { top: 48, height: 32, width: 87, right: 7, left: 278 }
  let windowWidth = 375
  let platform = ''
  try {
    menu = wx.getMenuButtonBoundingClientRect()
    const sys = wx.getWindowInfo ? wx.getWindowInfo() : wx.getSystemInfoSync()
    windowWidth = sys.windowWidth || 375
    platform = (sys.platform || '').toLowerCase()
  } catch (e) {}
  const minTapPx = Math.ceil((88 * windowWidth) / 750)
  const menuHeight = Math.max(minTapPx, menu.height || 32)
  const menuTop = menu.top || 48
  const sidePad = Math.max(8, windowWidth - (menu.right || windowWidth - 7))
  return {
    menuHeight,
    menuTop,
    sidePad,
    windowWidth,
    statusBarHeight: menuTop,
    navTotal: menuTop + menuHeight + 8,
    backSize: menuHeight,
    backMark: '‹',
    /** Android 常无可靠 backdrop-filter，蒙版提到约 0.72 */
    solidGlass: platform.indexOf('android') >= 0
  }
}

module.exports = { getNavLayout }
