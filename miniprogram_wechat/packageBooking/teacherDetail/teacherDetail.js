const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: {
    id: 0,
    teacher: null,
    chatOpen: false,
    chatReason: '',
    busy: false,
    netFail: false
  },
  onLoad(options) {
    const id = Number(options.id || 0)
    this.setData({ id })
    if (id) this.load()
  },
  onPullDownRefresh() {
    this.load()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  load() {
    const id = this.data.id
    if (!id) return
    this.setData({ netFail: false })
    bridge.getTeacher(
      id,
      (t) => {
        const chatOpen = !!(t && t.chat_open)
        const chatReason =
          (t && t.chat_disabled_reason) || (!chatOpen ? '暂未开放聊天' : '')
        this.setData({
          teacher: t,
          chatOpen,
          chatReason,
          netFail: false
        })
      },
      () => this.setData({ netFail: true })
    )
  },
  onChat() {
    if (this.data.busy) return
    if (!this.data.chatOpen) {
      wx.showToast({ title: this.data.chatReason || '暂未开放聊天', icon: 'none' })
      return
    }
    const tid = this.data.id
    app.requireLogin((ok) => {
      if (!ok) return
      this.setData({ busy: true })
      bridge.openChatThread(
        { kind: 'teacher', peer_id: tid, body: '' },
        (thread) => {
          this.setData({ busy: false })
          const id = thread && thread.id
          if (!id) {
            wx.showToast({ title: '无法打开会话', icon: 'none' })
            return
          }
          const name = encodeURIComponent((this.data.teacher && this.data.teacher.name) || '老师')
          wx.navigateTo({
            url: '/packageBooking/chat/chat?threadId=' + id + '&title=' + name + '&kind=teacher'
          })
        },
        (err) => {
          this.setData({ busy: false })
          const detail = (err && err.detail) || '暂未开放聊天'
          this.setData({ chatOpen: false, chatReason: detail })
          wx.showToast({ title: detail, icon: 'none' })
        }
      )
    })
  }
})
