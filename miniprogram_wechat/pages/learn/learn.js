const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const storeCtx = require('../../utils/store_ctx')
const app = getApp()

Page({
  data: {
    tab: 'course',
    courses: [],
    quizzes: [],
    onSite: [],
    next: null
  },
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 1 })
    }
    this.loadBoard()
    this.loadLearn()
  },
  onPullDownRefresh() {
    this.loadBoard()
    this.loadLearn()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  onTab(e) {
    this.setData({ tab: e.currentTarget.dataset.t })
  },
  loadBoard() {
    const sid = storeCtx.getSelectedStoreId()
    const cached = cache.pubGet(storeCtx.storeKey(sid || 1, 'teacherBoard'))
    if (cached && cached.data) this._applyBoard(cached.data)
    bridge.teacherBoard(
      (board) => {
        const id = (board && board.store_id) || sid || 1
        cache.pubSet(storeCtx.storeKey(id, 'teacherBoard'), board)
        this._applyBoard(board)
      },
      () => {}
    )
  },
  _applyBoard(board) {
    this.setData({
      onSite: (board && board.on_site) || [],
      next: (board && board.next) || null
    })
  },
  loadLearn() {
    bridge.learnCourses(
      (d) => this.setData({ courses: (d && d.items) || [] }),
      () => {}
    )
    bridge.learnQuizzes(
      (d) => this.setData({ quizzes: (d && d.items) || [] }),
      () => {}
    )
  },
  goTeachers() {
    wx.navigateTo({ url: '/packageBooking/teachers/teachers' })
  },
  goCourse(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: '/packageLearn/learnCourse/learnCourse?id=' + id })
  },
  goQuiz(e) {
    const id = e.currentTarget.dataset.id
    const locked = !!e.currentTarget.dataset.locked
    if (locked) {
      wx.showModal({
        title: '需购买套餐',
        content: '该测试需要课程套餐',
        confirmText: '去购买',
        success: (res) => {
          if (res.confirm) wx.navigateTo({ url: '/packageShop/shop/shop' })
        }
      })
      return
    }
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/packageUser/login/login' })
      return
    }
    wx.navigateTo({ url: '/packageLearn/learnQuiz/learnQuiz?id=' + id })
  }
})
