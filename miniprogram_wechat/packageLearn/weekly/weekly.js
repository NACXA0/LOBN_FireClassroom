const bridge = require('../../utils/api')

Page({
  data: {
    minutes: 0,
    attemptCount: 0,
    rateText: '',
    arrowLabel: '',
    conquered: 0
  },
  onShow() {
    bridge.learnWeekly(
      (d) => {
        const arrowMap = { up: '↑', down: '↓', flat: '→' }
        this.setData({
          minutes: (d && d.minutes) || 0,
          attemptCount: (d && d.attempt_count) || 0,
          rateText: d && d.correct_rate != null ? Math.round(d.correct_rate * 100) + '%' : '',
          arrowLabel: arrowMap[(d && d.trend_arrow) || ''] || '',
          conquered: (d && d.conquered) || 0
        })
      },
      () => wx.showToast({ title: '加载失败', icon: 'none' })
    )
  }
})
