const bridge = require('../../utils/api')
const app = getApp()

Page({
  data: {
    isLogin: false,
    nickname: '',
    nicknameDraft: '',
    needNickname: false,
    tier: 'locked',
    answered: 0,
    unlockAt: 10,
    passPct: '',
    bandLow: '',
    bandHigh: '',
    basis: '',
    trendArrow: '',
    trendArrowLabel: '',
    todayTask: null,
    openWrongs: 0,
    weekMinutes: 0,
    showWrongs: false,
    showMinutes: true,
    showWeekly: false,
    ctaLabel: '微信登录',
    netFail: false,
    nextQuizId: 0,
    inviteCode: ''
  },
  onShow() {
    if (typeof this.getTabBar === 'function' && this.getTabBar()) {
      this.getTabBar().setData({ selected: 2 })
    }
    bridge.trackEvent('mine', 'open')
    this.reload()
  },
  onPullDownRefresh() {
    this.reload()
    setTimeout(() => wx.stopPullDownRefresh(), 400)
  },
  reload() {
    const logged = !!(app.globalData.isLogin && app.globalData.accessToken)
    this.setData({ isLogin: logged, netFail: false })
    if (!logged) {
      this.setData({ ctaLabel: '微信登录' })
      return
    }
    const u = app.globalData.userProfile || {}
    const nick = u.nickname || '微信用户'
    this.setData({
      nickname: nick,
      nicknameDraft: nick === '微信用户' ? '' : nick,
      needNickname: !!u.need_nickname || nick === '微信用户',
      inviteCode: u.invite_code || ''
    })
    bridge.me(
      (me) => {
        if (!me) return
        app.globalData.userProfile = Object.assign({}, app.globalData.userProfile || {}, me)
        const n = me.nickname || '微信用户'
        this.setData({
          inviteCode: me.invite_code || '',
          nickname: n,
          nicknameDraft: n === '微信用户' ? '' : n,
          needNickname: !!me.need_nickname || n === '微信用户'
        })
      },
      () => {}
    )
    bridge.learnDashboard(
      (d) => this._apply(d),
      () => this.setData({ netFail: true, ctaLabel: '刷 10 题' })
    )
  },
  _apply(d) {
    const tier = d.tier || 'locked'
    let passPct = ''
    let bandLow = ''
    let bandHigh = ''
    if (tier === 'precise' && d.pass_rate != null) {
      passPct = Math.round(d.pass_rate * 100)
    }
    if (tier === 'band') {
      bandLow = Math.round((d.pass_rate_low || 0) * 100)
      bandHigh = Math.round((d.pass_rate_high || 0) * 100)
    }
    const arrow = d.trend_arrow || ''
    const arrowMap = { up: '↑', down: '↓', flat: '→' }
    const todayTask = d.today_task || null
    let ctaLabel = '刷 10 题'
    if (tier === 'locked') ctaLabel = '刷 10 题'
    else if (todayTask && todayTask.kind === 'review_wrongs') ctaLabel = '复习错题'
    else ctaLabel = '继续刷题'

    this.setData({
      tier,
      answered: d.answered || 0,
      unlockAt: d.unlock_at || 10,
      passPct,
      bandLow,
      bandHigh,
      basis: d.basis || '',
      trendArrow: arrow,
      trendArrowLabel: arrowMap[arrow] || '',
      todayTask,
      openWrongs: d.open_wrongs || 0,
      weekMinutes: d.week_minutes || 0,
      showWrongs: (d.open_wrongs || 0) > 0 || (d.conquered_wrongs || 0) > 0,
      showMinutes: true,
      showWeekly: (d.answered || 0) > 0,
      ctaLabel,
      nextQuizId: (d.next_quiz && d.next_quiz.id) || 0
    })
  },
  onHeaderTap() {
    if (!this.data.isLogin) this.goLogin()
  },
  onNicknameBlur(e) {
    const name = ((e && e.detail && e.detail.value) || '').trim()
    if (!name) return
    bridge.updateProfile(
      { nickname: name },
      (me) => {
        const n = (me && me.nickname) || name
        app.globalData.userProfile = Object.assign({}, app.globalData.userProfile || {}, me || {}, {
          nickname: n,
          need_nickname: false
        })
        this.setData({
          nickname: n,
          nicknameDraft: n,
          needNickname: false
        })
        wx.showToast({ title: '已更新昵称', icon: 'success' })
      },
      () => wx.showToast({ title: '保存失败', icon: 'none' })
    )
  },
  goLogin() {
    app.requireLogin((ok) => {
      if (ok) this.reload()
    })
  },
  copyInvite() {
    if (!this.data.inviteCode) return
    wx.setClipboardData({ data: String(this.data.inviteCode) })
  },
  goSettings() {
    wx.navigateTo({ url: '/packageUser/settings/settings' })
  },
  onSettingsOrLogin() {
    if (!this.data.isLogin) {
      this.goLogin()
      return
    }
    this.goSettings()
  },
  goWrongs() {
    app.requireLogin((ok) => {
      if (ok) wx.navigateTo({ url: '/packageLearn/wrongs/wrongs' })
    })
  },
  goWeekly() {
    app.requireLogin((ok) => {
      if (ok) wx.navigateTo({ url: '/packageLearn/weekly/weekly' })
    })
  },
  goQuizzes() {
    app.requireLogin((ok) => {
      if (!ok) return
      if (this.data.nextQuizId) {
        wx.navigateTo({ url: '/packageLearn/learnQuiz/learnQuiz?id=' + this.data.nextQuizId })
        return
      }
      bridge.learnQuizzes(
        (res) => {
          const items = (res && res.items) || []
          const first = items.find((q) => !q.locked) || items[0]
          if (first) wx.navigateTo({ url: '/packageLearn/learnQuiz/learnQuiz?id=' + first.id })
          else wx.showToast({ title: '暂无测验', icon: 'none' })
        },
        () => wx.showToast({ title: '加载失败', icon: 'none' })
      )
    })
  },
  goFirstMock() {
    this.goQuizzes()
  },
  onPrimary() {
    if (!this.data.isLogin) {
      this.goLogin()
      return
    }
    if (this.data.ctaLabel === '复习错题') {
      this.goWrongs()
      return
    }
    this.goQuizzes()
  }
})
