const bridge = require('../../utils/api')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

Page({
  data: {
    tip: '一次购买成单。天卡按天计，当日有效（或按店内小时设置）。',
    sessionTip: '用一天后当天有效',
    statusNum: '—',
    statusLabel: '未开通',
    statusSub: '',
    statusWarn: false,
    subsPrimary: [],
    subsMore: [],
    packsCoursePrimary: [],
    packsCourseMore: [],
    packsPrimary: [],
    packsMore: [],
    showMore: false,
    showMoreSubs: false,
    showMoreCourse: false,
    selectedKey: '',
    byKey: {},
    busy: false,
    loadingLate: false,
    formError: ''
  },
  _timer: null,
  onShow() {
    this.loadStatus()
    // 商品价目可公开浏览；购买时再登录
    bridge.siteFeatures(
      (f) => {
        const h = Number(f.session_valid_hours || 0)
        this.setData({
          sessionTip: h > 0 ? '用一天后 ' + h + ' 小时内有效' : '用一天后当天有效',
          tip:
            h > 0
              ? '一次购买成单。天卡按天计，用一天后 ' + h + ' 小时内有效（当天截断）。'
              : '一次购买成单。天卡按天计，用一天后当天内有效。'
        })
      },
      () => {}
    )
    bridge.listProducts(
      (data) => {
        const items = (data && data.items) || []
        const byKey = {}
        const mapItem = (p) => {
          const key = String(p.id)
          const unavailable = Number(p.stores_unavailable || 0)
          const row = {
            ...p,
            key,
            priceYuan: (Number(p.price_fen || 0) / 100).toFixed(2),
            dailyLabel: p.daily_visits > 0 ? p.daily_visits + ' 次' : '不限次',
            storesUnavailable: unavailable > 0 ? unavailable : 0
          }
          byKey[key] = row
          return row
        }
        const subs = items.filter((p) => p.kind === 'subscription').map(mapItem)
        const packsCourse = items
          .filter((p) => p.kind === 'course_pack')
          .map((p) => {
            const row = mapItem(p)
            const titles = p.course_titles || []
            row.courseLabel = titles.length ? titles.join('、') : '全部课程'
            return row
          })
        const packs = items.filter((p) => p.kind === 'session_pack').map(mapItem)
        const selectedKey =
          (subs[0] && subs[0].key) ||
          (packsCourse[0] && packsCourse[0].key) ||
          (packs[0] && packs[0].key) ||
          ''
        this.setData({
          subsPrimary: subs.slice(0, 3),
          subsMore: subs.slice(3),
          packsCoursePrimary: packsCourse.slice(0, 3),
          packsCourseMore: packsCourse.slice(3),
          packsPrimary: packs.slice(0, 3),
          packsMore: packs.slice(3),
          byKey,
          selectedKey
        })
      },
      () => this.setData({ formError: '商品加载失败' })
    )
  },
  onUnload() {
    if (this._timer) clearTimeout(this._timer)
  },
  loadStatus() {
    if (!app.globalData.isLogin) {
      this.setData({
        statusNum: '—',
        statusLabel: '未开通',
        statusSub: '登录后查看资格',
        statusWarn: false
      })
      return
    }
    bridge.shopMe(
      (s) => {
        const remain = (s && s.session_remaining) || 0
        if (s && s.subscription_active && s.subscription_expire_ts) {
          const left = s.subscription_expire_ts - Date.now() / 1000
          const d = new Date(s.subscription_expire_ts * 1000)
          const dateStr =
            d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate())
          if (left > 0 && left <= 7 * 86400) {
            this.setData({
              statusNum: Math.max(1, Math.ceil(left / 86400)),
              statusLabel: '订阅天',
              statusSub: '将于 ' + dateStr + ' 到期',
              statusWarn: true
            })
            return
          }
          if (left > 0) {
            this.setData({
              statusNum: '订',
              statusLabel: '订阅中',
              statusSub: '到期 ' + dateStr,
              statusWarn: false
            })
            return
          }
        }
        if (remain > 0) {
          this.setData({
            statusNum: String(remain),
            statusLabel: '天卡剩余',
            statusSub: remain <= 3 ? '用完后按天付费' : '',
            statusWarn: remain <= 3
          })
          return
        }
        this.setData({
          statusNum: '0',
          statusLabel: '未开通',
          statusSub: '选择下方档位开通',
          statusWarn: true
        })
      },
      () => {}
    )
  },
  onSelect(e) {
    this.setData({ selectedKey: e.currentTarget.dataset.key, formError: '' })
  },
  goStoresInfo(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: '/packageShop/productStores/productStores?id=' + id })
  },
  toggleMore() {
    this.setData({ showMore: !this.data.showMore })
  },
  toggleMoreSubs() {
    this.setData({ showMoreSubs: !this.data.showMoreSubs })
  },
  toggleMoreCourse() {
    this.setData({ showMoreCourse: !this.data.showMoreCourse })
  },
  onBuy() {
    const item = this.data.byKey[this.data.selectedKey]
    if (!item || this.data.busy) return
    app.requireLogin((ok) => {
      if (!ok) return
      this.setData({ busy: true, loadingLate: false, formError: '' })
      if (this._timer) clearTimeout(this._timer)
      this._timer = setTimeout(() => {
        if (this.data.busy) this.setData({ loadingLate: true })
      }, 400)
      const key = 'shop-' + Date.now() + '-' + Math.random().toString(16).slice(2)
      bridge.shopOrder(
        item.id,
        key,
        (data) => {
          if (this._timer) clearTimeout(this._timer)
          const finishOk = (msg) => {
            this.setData({ busy: false, loadingLate: false })
            wx.showToast({ title: msg || '已购买', icon: 'none' })
          }
          const finishFail = (msg) => {
            this.setData({ busy: false, loadingLate: false, formError: msg || '购买失败' })
          }
          if (data && data.status === 'paid') {
            finishOk(data.message)
            return
          }
          if (data && data.need_pay && data.pay && data.pay.pay_params) {
            bridge.requestPaymentParams(
              data.pay.pay_params,
              () => finishOk(data.message || '支付成功'),
              (err) => finishFail((err && err.errMsg) || '支付取消')
            )
            return
          }
          if (data && data.id && data.pay_status === 'unpaid') {
            bridge.shopPay(
              data.id,
              (payData) => {
                const params = (payData.pay && payData.pay.pay_params) || {}
                bridge.requestPaymentParams(
                  params,
                  () => finishOk('支付成功'),
                  (err) => finishFail((err && err.errMsg) || '支付取消')
                )
              },
              (err) => finishFail((err && err.detail) || '拉起支付失败')
            )
            return
          }
          finishFail((data && data.message) || '待支付')
        },
        (err) => {
          if (this._timer) clearTimeout(this._timer)
          this.setData({
            busy: false,
            loadingLate: false,
            formError: (err && err.detail) || '购买失败'
          })
        }
      )
    })
  }
})

