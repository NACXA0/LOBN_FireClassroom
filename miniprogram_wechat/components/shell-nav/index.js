const { getNavLayout } = require('../../utils/nav_layout')

Component({
  properties: {
    title: { type: String, value: '' }
  },
  data: {
    menuTop: 48,
    backSize: 32,
    navTotal: 88
  },
  lifetimes: {
    attached() {
      const layout = getNavLayout()
      this.setData({
        menuTop: layout.menuTop,
        backSize: layout.backSize,
        navTotal: layout.navTotal
      })
    }
  }
})
