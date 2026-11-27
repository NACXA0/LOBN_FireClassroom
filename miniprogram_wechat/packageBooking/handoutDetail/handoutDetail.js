const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: {
    id: 0,
    token: '',
    title: '',
    blocks: [],
    netFail: false,
    denied: '',
    loading: true
  },
  onLoad(options) {
    const id = Number(options.id || 0)
    const token = options.token || ''
    this.setData({ id, token })
    if (id) this.load()
  },
  load() {
    const { id, token } = this.data
    if (!id) return
    this.setData({ netFail: false, denied: '', loading: true })
    bridge.getHandout(
      id,
      token,
      (res) => {
        this.setData({
          title: (res && res.title) || '课件',
          blocks: (res && res.blocks) || [],
          loading: false,
          netFail: false,
          denied: ''
        })
      },
      (err) => {
        const detail = (err && err.detail) || ''
        if (String(detail).indexOf('到店') >= 0 || String(detail).indexOf('无权') >= 0) {
          this.setData({ denied: detail || '到店后可见', loading: false })
          return
        }
        this.setData({ netFail: true, loading: false })
      }
    )
  },
  onOpenFile(e) {
    const url = e.currentTarget.dataset.url
    const name = e.currentTarget.dataset.name || '文件'
    if (!url) return
    const base = (app.globalData && app.globalData.baseUrl) || ''
    const full = /^https?:\/\//i.test(url) ? url : base.replace(/\/$/, '') + url
    wx.showLoading({ title: '打开中' })
    wx.downloadFile({
      url: full,
      success(res) {
        wx.hideLoading()
        if (res.statusCode === 200 && res.tempFilePath) {
          wx.openDocument({
            filePath: res.tempFilePath,
            showMenu: true,
            fail() {
              wx.showToast({ title: '无法预览 ' + name, icon: 'none' })
            }
          })
        } else {
          wx.showToast({ title: '下载失败', icon: 'none' })
        }
      },
      fail() {
        wx.hideLoading()
        wx.showToast({ title: '下载失败', icon: 'none' })
      }
    })
  }
})
