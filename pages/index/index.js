const bridge = require('../api_bridge')
const app = getApp()

const STATUS_MAP = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开启',
  closed: '关闭',
  fault: '故障'
}

Page({
  data: {
    room: null,
    gateText: '',
    innerText: '',
    tip: '支付或核销成功不等于门已开。里门由办公室总控执行；大门仅展示状态。',
    showRooms: false,
    rooms: [],
    openBusy: false,
    openMsg: ''
  },
  onShow() {
    this.load()
  },
  load() {
    bridge.getClassroom(
      (room) => {
        this.setData({
          room,
          gateText: STATUS_MAP[(room.gate && room.gate.status) || 'disconnected'] || '未知',
          innerText: STATUS_MAP[(room.inner && room.inner.status) || 'unknown'] || '未知'
        })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '教室加载失败', icon: 'none' })
    )
  },
  onBook() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    const id = (this.data.room && this.data.room.id) || 1
    wx.navigateTo({ url: '/pages/booking/booking?roomId=' + id })
  },
  onOpenDoor() {
    if (!app.globalData.isLogin) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    if (this.data.openBusy) return
    this.setData({ openBusy: true, openMsg: '' })
    bridge.requestDoorOpen(
      (data) => {
        this.setData({ openBusy: false })
        if (data.doors) {
          const g = data.doors.gate || {}
          const i = data.doors.inner || {}
          this.setData({
            gateText: STATUS_MAP[g.status || 'disconnected'] || '未知',
            innerText: STATUS_MAP[i.status || 'unknown'] || '未知'
          })
        }
        if (data.accepted) {
          this.setData({ openMsg: data.message || '已请求里门，等待总控' })
          wx.showToast({ title: '已请求' })
        } else {
          this.setData({ openMsg: data.reason || '无法开门' })
          wx.showToast({ title: data.reason || '无法开门', icon: 'none' })
        }
      },
      (err) => {
        this.setData({ openBusy: false, openMsg: (err && err.detail) || '请求失败' })
        wx.showToast({ title: '请求失败', icon: 'none' })
      }
    )
  },
  toggleRooms() {
    const next = !this.data.showRooms
    this.setData({ showRooms: next })
    if (next && !this.data.rooms.length) {
      bridge.listRooms(
        (rooms) => this.setData({ rooms: rooms || [] }),
        () => {}
      )
    }
  }
})
