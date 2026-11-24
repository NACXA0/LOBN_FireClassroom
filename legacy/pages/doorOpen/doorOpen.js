const bridge = require('../api_bridge')

const STATUS_MAP = {
  disconnected: '未连接',
  unknown: '未知',
  open: '开启',
  closed: '关闭',
  fault: '故障'
}

Page({
  data: {
    reason: '',
    grantId: '',
    busy: false,
    gateText: '未连接',
    innerText: '未知'
  },
  onShow() {
    this.refreshDoors()
  },
  refreshDoors() {
    bridge.doorStatus(
      (room) => {
        this.setData({
          gateText: STATUS_MAP[(room.gate && room.gate.status) || 'disconnected'] || '未知',
          innerText: STATUS_MAP[(room.inner && room.inner.status) || 'unknown'] || '未知'
        })
      },
      () => {}
    )
  },
  onRequestOpen() {
    if (this.data.busy) return
    this.setData({ busy: true })
    bridge.requestDoorOpen(
      (data) => {
        this.setData({ busy: false })
        if (data.doors) {
          const g = data.doors.gate || {}
          const i = data.doors.inner || {}
          this.setData({
            gateText: STATUS_MAP[g.status || 'disconnected'] || '未知',
            innerText: STATUS_MAP[i.status || 'unknown'] || '未知'
          })
        }
        if (data.accepted) {
          this.setData({ grantId: data.grant_id, reason: data.message || '已请求开启里门，等待总控' })
          wx.showToast({ title: '已请求里门' })
        } else {
          this.setData({ reason: data.reason || '无法开门' })
          wx.showToast({ title: data.reason || '无法开门', icon: 'none' })
        }
      },
      (err) => {
        this.setData({ busy: false, reason: (err && err.detail) || '请求失败' })
        wx.showToast({ title: '请求失败', icon: 'none' })
      }
    )
  }
})
