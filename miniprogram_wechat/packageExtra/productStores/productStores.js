const bridge = require('../../utils/api')

Page({
  data: { title: '', names: [], allStores: false },
  onLoad(opt) {
    const id = Number(opt.id || 0)
    bridge.listProducts(
      (data) => {
        const items = (data && data.items) || []
        const p = items.find((x) => x.id === id)
        if (!p) {
          this.setData({ title: '商品', allStores: true, names: [] })
          return
        }
        const ids = p.store_ids || []
        const names = p.store_names || []
        this.setData({
          title: p.title || '商品',
          allStores: !ids.length,
          names: names.length ? names : ids.map((i) => '门店 #' + i)
        })
      },
      () => this.setData({ title: '加载失败' })
    )
  }
})
