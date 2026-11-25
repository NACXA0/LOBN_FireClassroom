const { getNavLayout } = require('../../utils/nav_layout')

Component({
  properties: {
    title: { type: String, value: '' },
    fallbackTab: { type: String, value: '/pages/index/index' }
  },
  data: {
    menuTop: 48,
    backSize: 32,
    sidePad: 12,
    navTotal: 88,
    backMark: '‹'
  },
  lifetimes: {
    attached() {
      const layout = getNavLayout()
      this.setData({
        menuTop: layout.menuTop,
        backSize: Math.max(layout.backSize, 32),
        sidePad: layout.sidePad,
        navTotal: layout.navTotal,
        backMark: layout.backMark
      })
    }
  },
  methods: {
    onBack() {
      wx.navigateBack({
        fail: () => wx.switchTab({ url: this.data.fallbackTab })
      })
    }
  }
})
