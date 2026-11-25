const bridge = require('../../utils/api')

Page({
  data: {
    groups: [],
    loading: true
  },
  onShow() {
    this.load()
  },
  onPullDownRefresh() {
    this.load()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  load() {
    this.setData({ loading: true })
    bridge.learnWrongs(
      (d) => this.setData({ groups: (d && d.groups) || [], loading: false }),
      () => {
        this.setData({ loading: false })
        wx.showToast({ title: '加载失败', icon: 'none' })
      }
    )
  },
  onNote(e) {
    const id = e.currentTarget.dataset.id
    const note = (e.detail && e.detail.value) || ''
    bridge.learnWrongNote(
      id,
      note,
      () => wx.showToast({ title: '已保存' }),
      () => wx.showToast({ title: '保存失败', icon: 'none' })
    )
  },
  goQuiz(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: '/packageLearn/learnQuiz/learnQuiz?id=' + id })
  }
})
