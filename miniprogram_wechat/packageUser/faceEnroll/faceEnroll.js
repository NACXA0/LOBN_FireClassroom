const bridge = require('../../utils/api')

Page({
  data: { message: '' },
  takePhoto() {
    wx.chooseMedia({
      count: 1,
      mediaType: ['image'],
      success: (res) => {
        const path = res.tempFiles[0].tempFilePath
        bridge.enrollFace(
          path,
          (data) => {
            this.setData({ message: data.message || '已提交' })
            wx.showToast({ title: '已上传' })
          },
          (err) => wx.showToast({ title: (err && err.detail) || '失败', icon: 'none' })
        )
      }
    })
  }
})
