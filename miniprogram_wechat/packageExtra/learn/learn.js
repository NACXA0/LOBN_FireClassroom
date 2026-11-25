const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: { tab: 'course', courses: [], quizzes: [] },
  onShow() {
    this.load()
  },
  onTab(e) {
    this.setData({ tab: e.currentTarget.dataset.t })
  },
  load() {
    bridge.learnCourses(
      (d) => this.setData({ courses: (d && d.items) || [] }),
      () => {}
    )
    bridge.learnQuizzes(
      (d) => this.setData({ quizzes: (d && d.items) || [] }),
      () => {}
    )
  },
  goCourse(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: '/packageExtra/learnCourse/learnCourse?id=' + id })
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
          if (res.confirm) wx.navigateTo({ url: '/packageExtra/shop/shop' })
        }
      })
      return
    }
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/packageExtra/login/login' })
      return
    }
    wx.navigateTo({ url: '/packageExtra/learnQuiz/learnQuiz?id=' + id })
  }
})
