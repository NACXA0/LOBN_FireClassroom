const { getNavLayout } = require('../utils/nav_layout')

Component({
  data: {
    selected: 0,
    solidGlass: false,
    list: [
      {
        pagePath: '/pages/index/index',
        text: '首页',
        iconPath: '/pages/static/icon/home.png',
        selectedIconPath: '/pages/static/icon/home-in.png'
      },
      {
        pagePath: '/pages/orderList/orderList',
        text: '订单',
        iconPath: '/pages/static/icon/order.png',
        selectedIconPath: '/pages/static/icon/order-in.png'
      },
      {
        pagePath: '/pages/user/user',
        text: '我的',
        iconPath: '/pages/static/icon/my.png',
        selectedIconPath: '/pages/static/icon/my-in.png'
      }
    ]
  },
  lifetimes: {
    attached() {
      const layout = getNavLayout()
      this.setData({ solidGlass: !!layout.solidGlass })
    }
  },
  methods: {
    switchTab(e) {
      const path = e.currentTarget.dataset.path
      const index = Number(e.currentTarget.dataset.index)
      wx.switchTab({ url: path })
      this.setData({ selected: index })
    }
  }
})
