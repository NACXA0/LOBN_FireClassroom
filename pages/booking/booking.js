const bridge = require('../api_bridge')
const app = getApp()

function pad(n) {
  return n < 10 ? '0' + n : '' + n
}

function toLocalInput(d) {
  return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + 'T' + pad(d.getHours()) + ':' + pad(d.getMinutes())
}

Page({
  data: {
    roomId: 1,
    roomName: '消防教室',
    startLocal: '',
    endLocal: '',
    busy: false,
    showRoomPick: false,
    rooms: []
  },
  onLoad(options) {
    const roomId = Number(options.roomId || 1)
    const start = new Date(Date.now() + 3600 * 1000)
    start.setMinutes(0, 0, 0)
    const end = new Date(start.getTime() + 3600 * 1000)
    this.setData({
      roomId,
      startLocal: toLocalInput(start),
      endLocal: toLocalInput(end)
    })
    bridge.getClassroom(
      (room) => this.setData({ roomId: room.id || roomId, roomName: room.name || '消防教室' }),
      () => {}
    )
  },
  onStart(e) {
    this.setData({ startLocal: e.detail.value })
  },
  onEnd(e) {
    this.setData({ endLocal: e.detail.value })
  },
  toggleRoomPick() {
    const next = !this.data.showRoomPick
    this.setData({ showRoomPick: next })
    if (next && !this.data.rooms.length) {
      bridge.listRooms((rooms) => this.setData({ rooms: rooms || [] }), () => {})
    }
  },
  pickRoom(e) {
    const id = Number(e.currentTarget.dataset.id)
    const name = e.currentTarget.dataset.name
    this.setData({ roomId: id, roomName: name, showRoomPick: false })
  },
  onSubmit() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    if (this.data.busy) return
    const startTs = Date.parse(this.data.startLocal) / 1000
    const endTs = Date.parse(this.data.endLocal) / 1000
    if (!startTs || !endTs || endTs <= startTs) {
      wx.showToast({ title: '请选择有效时段', icon: 'none' })
      return
    }
    this.setData({ busy: true })
    bridge.createBooking(
      startTs,
      endTs,
      this.data.roomId,
      () => {
        this.setData({ busy: false })
        wx.showToast({ title: '预约成功' })
        setTimeout(() => wx.switchTab({ url: '/pages/orderList/orderList' }), 500)
      },
      (err) => {
        this.setData({ busy: false })
        wx.showToast({ title: (err && err.detail) || '预约失败', icon: 'none' })
      }
    )
  }
})
