const bridge = require('../../utils/api')

Page({
  data: {
    message: '',
    progress: 0,
    needed: 5,
    sessionId: '',
    capturing: false,
    cameraReady: false,
  },

  onShow() {
    this.setData({ cameraReady: true })
  },

  onHide() {
    this._cancelQuiet()
  },

  onUnload() {
    this._cancelQuiet()
  },

  _cancelQuiet() {
    const sid = this.data.sessionId
    if (!sid) return
    bridge.faceSessionCancel(sid, () => {}, () => {})
    this.setData({ sessionId: '', capturing: false })
  },

  startSession() {
    if (this.data.capturing) return
    this.setData({ message: '正在开始…', capturing: true, progress: 0 })
    bridge.faceSessionStart(
      (data) => {
        this.setData({
          sessionId: data.session_id,
          needed: data.needed || 5,
          progress: data.progress || 0,
          message: data.message || '请正对摄像头',
        })
        this._snapLoop()
      },
      (err) => {
        this.setData({
          capturing: false,
          message: (err && (err.detail || err.message)) || '无法开始采集',
        })
      }
    )
  },

  _snapLoop() {
    if (!this.data.capturing || !this.data.sessionId) return
    const ctx = wx.createCameraContext()
    ctx.takePhoto({
      quality: 'normal',
      success: (res) => {
        bridge.faceSessionFrame(
          this.data.sessionId,
          res.tempImagePath,
          (data) => {
            const progress = data.progress || this.data.progress
            const needed = data.needed || this.data.needed
            const hint = data.hint || data.reason || ''
            this.setData({ progress, needed, message: hint })
            if (data.done) {
              const status = data.face_status || 'accepted'
              this.setData({
                capturing: false,
                sessionId: '',
                message: status === 'accepted' ? '采集完成，门口可识别' : hint,
              })
              const app = getApp()
              if (app && app.globalData) {
                app.globalData.userProfile = Object.assign({}, app.globalData.userProfile || {}, {
                  face_status: status
                })
              }
              wx.showToast({ title: '完成', icon: 'success' })
              return
            }
            // 不合格也继续；稍等再采，给姿态变化时间
            setTimeout(() => this._snapLoop(), data.ok ? 450 : 700)
          },
          (err) => {
            this.setData({
              message: (err && (err.detail || err.message)) || '帧上传失败',
            })
            setTimeout(() => this._snapLoop(), 900)
          }
        )
      },
      fail: () => {
        this.setData({ message: '拍照失败，请检查相机权限' })
        setTimeout(() => this._snapLoop(), 1000)
      },
    })
  },

  stopSession() {
    this._cancelQuiet()
    this.setData({ capturing: false, message: '已取消' })
  },
})
