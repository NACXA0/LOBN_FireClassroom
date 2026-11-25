const bridge = require('../../utils/api')
const app = getApp()

const KIND = { pdf: 'PDF', word: 'Word', ppt: 'PPT', images: '图片' }

Page({
  data: { title: '', materials: [], courseId: 0 },
  onLoad(opt) {
    this.setData({ courseId: Number(opt.id || 0) })
  },
  onShow() {
    if (!this.data.courseId) return
    bridge.learnCourse(
      this.data.courseId,
      (d) => {
        const materials = ((d && d.materials) || []).map((m) => ({
          ...m,
          kindLabel: KIND[m.kind] || m.kind
        }))
        this.setData({ title: (d && d.title) || '课件', materials })
      },
      (err) => wx.showToast({ title: (err && err.detail) || '加载失败', icon: 'none' })
    )
  },
  onOpen(e) {
    const id = e.currentTarget.dataset.id
    const locked = !!e.currentTarget.dataset.locked
    if (locked) {
      wx.showModal({
        title: '需购买套餐',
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
    bridge.learnOpenMaterial(
      id,
      (m) => this._open(m),
      (err) => {
        const detail = (err && err.detail) || '无法打开'
        if (String(detail).indexOf('套餐') >= 0) {
          wx.showModal({
            title: detail,
            confirmText: '去购买',
            success: (res) => {
              if (res.confirm) wx.navigateTo({ url: '/packageExtra/shop/shop' })
            }
          })
        } else {
          wx.showToast({ title: detail, icon: 'none' })
        }
      }
    )
  },
  _open(m) {
    if (m.kind === 'images') {
      const urls = (m.image_urls || []).map((u) => bridge.mediaUrl(u)).filter(Boolean)
      if (!urls.length && m.file_url) {
        const one = bridge.mediaUrl(m.file_url)
        if (one) urls.push(one)
      }
      if (!urls.length) {
        wx.showToast({ title: '没有图片', icon: 'none' })
        return
      }
      wx.previewImage({ urls, current: urls[0] })
      return
    }
    const url = bridge.mediaUrl(m.file_url)
    if (!url) {
      wx.showToast({ title: '文件缺失', icon: 'none' })
      return
    }
    wx.downloadFile({
      url,
      success: (res) => {
        if (res.statusCode !== 200) {
          wx.showToast({ title: '下载失败', icon: 'none' })
          return
        }
        wx.openDocument({
          filePath: res.tempFilePath,
          showMenu: true,
          fail: () => {
            wx.setClipboardData({ data: url })
            wx.showToast({ title: '已复制链接', icon: 'none' })
          }
        })
      },
      fail: () => {
        wx.setClipboardData({ data: url })
        wx.showToast({ title: '已复制链接', icon: 'none' })
      }
    })
  }
})
