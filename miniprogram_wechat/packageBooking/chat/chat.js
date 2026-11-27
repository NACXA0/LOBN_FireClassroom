const bridge = require('../../utils/api')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function fmtTime(ts) {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  return pad(d.getHours()) + ':' + pad(d.getMinutes())
}

Page({
  data: {
    threadId: 0,
    title: '对话',
    kind: '',
    messages: [],
    draft: '',
    busy: false,
    netFail: false,
    emptyHint: ''
  },
  _poll: null,
  onLoad(options) {
    const threadId = Number(options.threadId || 0)
    let title = '对话'
    try {
      title = decodeURIComponent(options.title || '') || title
    } catch (e) {}
    this.setData({
      threadId,
      title,
      kind: options.kind || '',
      emptyHint: options.kind === 'store_cs' ? '已发送到店申请，等待客服回复' : '打个招呼开始聊天'
    })
    if (threadId) this.load()
  },
  onShow() {
    this._startPoll()
  },
  onHide() {
    this._stopPoll()
  },
  onUnload() {
    this._stopPoll()
  },
  _startPoll() {
    this._stopPoll()
    this._poll = setInterval(() => {
      if (this.data.threadId) this.load(true)
    }, 5000)
  },
  _stopPoll() {
    if (this._poll) {
      clearInterval(this._poll)
      this._poll = null
    }
  },
  load(silent) {
    const id = this.data.threadId
    if (!id) return
    if (!silent) this.setData({ netFail: false })
    bridge.listChatMessages(
      id,
      (res) => {
        const items = ((res && res.items) || []).map((m) => ({
          ...m,
          mine: m.sender_role === 'user',
          timeLabel: fmtTime(m.created_at),
          slotHint:
            m.meta && m.meta.type === 'slot_inquiry'
              ? '时段咨询'
              : ''
        }))
        this.setData({ messages: items, netFail: false })
      },
      () => {
        if (!silent) this.setData({ netFail: true })
      }
    )
  },
  onInput(e) {
    this.setData({ draft: e.detail.value || '' })
  },
  onSend() {
    const body = (this.data.draft || '').trim()
    if (!body || this.data.busy) return
    app.requireLogin((ok) => {
      if (!ok) return
      this.setData({ busy: true })
      bridge.postChatMessage(
        this.data.threadId,
        body,
        () => {
          this.setData({ busy: false, draft: '' })
          this.load(true)
        },
        (err) => {
          this.setData({ busy: false })
          wx.showToast({ title: (err && err.detail) || '发送失败', icon: 'none' })
        }
      )
    })
  }
})
