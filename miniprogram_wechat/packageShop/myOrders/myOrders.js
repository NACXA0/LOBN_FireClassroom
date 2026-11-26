const bridge = require('../../utils/api')
const app = getApp()

const PAY_TEXT = {
  unpaid: '待支付',
  paying: '支付中',
  paid: '已支付',
  closed: '已关闭',
  refunding: '退款中',
  refunded: '已退款',
  partial_refunded: '部分退款'
}

Page({
  data: { items: [], isLogin: false },
  onShow() {
    this.setData({ isLogin: !!app.globalData.isLogin })
    if (!app.globalData.isLogin) return
    this.load()
  },
  goLogin() {
    app.requireLogin((ok) => {
      if (ok) {
        this.setData({ isLogin: true })
        this.load()
      }
    })
  },
  load() {
    bridge.listShopOrders(
      (data) => {
        const items = ((data && data.items) || []).map((o) => ({
          ...o,
          payText: PAY_TEXT[o.pay_status] || o.status,
          amountYuan: (Number(o.amount_fen || 0) / 100).toFixed(2),
          canRefund:
            (o.pay_status === 'paid' || o.pay_status === 'partial_refunded') &&
            Number(o.amount_fen || 0) > Number(o.refunded_fen || 0)
        }))
        this.setData({ items })
      },
      () => this.setData({ items: [] })
    )
  },
  onRefund(e) {
    const id = e.currentTarget.dataset.id
    wx.showModal({
      title: '申请退款',
      editable: true,
      placeholderText: '退款原因（可选）',
      success: (res) => {
        if (!res.confirm) return
        bridge.applyShopRefund(
          id,
          res.content || '',
          (data) => {
            wx.showToast({
              title: data.status === 'refunded' ? '已退款' : '已提交',
              icon: 'none'
            })
            this.load()
          },
          (err) => wx.showToast({ title: (err && err.detail) || '失败', icon: 'none' })
        )
      }
    })
  }
})
