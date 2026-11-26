const bridge = require('../../utils/api')
const loginGate = require('../../utils/login_gate')

Component({
  data: {
    show: false,
    agreed: false,
    shake: false,
    busy: false,
    busyLate: false,
    error: '',
    appName: '消防教室',
    needNickStep: false,
    nicknameDraft: ''
  },
  lifetimes: {
    attached() {
      const app = getApp()
      this.setData({ appName: (app && app.globalData && app.globalData.appName) || '消防教室' })
      this._unsub = loginGate.subscribe((show) => {
        this.setData({
          show: !!show,
          error: show ? '' : this.data.error,
          agreed: show ? false : this.data.agreed,
          shake: false,
          busy: false,
          busyLate: false,
          needNickStep: false,
          nicknameDraft: ''
        })
      })
    },
    detached() {
      if (this._unsub) this._unsub()
      if (this._timer) clearTimeout(this._timer)
      if (this._shakeTimer) clearTimeout(this._shakeTimer)
    }
  },
  methods: {
    noop() {},
    onClose() {
      if (this.data.busy) return
      if (this.data.needNickStep) {
        loginGate.close(true)
        return
      }
      loginGate.close(false)
    },
    onToggleAgree() {
      this.setData({ agreed: !this.data.agreed, shake: false })
    },
    goTerms() {
      wx.navigateTo({ url: '/packageUser/terms/terms' })
    },
    goPrivacy() {
      wx.navigateTo({ url: '/packageUser/privacy/privacy' })
    },
    onLogin() {
      if (this.data.busy) return
      if (!this.data.agreed) {
        this.setData({ shake: true })
        if (this._shakeTimer) clearTimeout(this._shakeTimer)
        this._shakeTimer = setTimeout(() => this.setData({ shake: false }), 450)
        return
      }
      this.setData({ busy: true, busyLate: false, error: '' })
      if (this._timer) clearTimeout(this._timer)
      this._timer = setTimeout(() => {
        if (this.data.busy) this.setData({ busyLate: true })
      }, 400)
      bridge.loginWithWxCode(
        () => {
          if (this._timer) clearTimeout(this._timer)
          const app = getApp()
          bridge.me(
            (u) => {
              if (app && app.globalData) app.globalData.userProfile = u
              const need = !!(u && (u.need_nickname || !u.nickname || u.nickname === '微信用户'))
              this.setData({
                busy: false,
                busyLate: false,
                needNickStep: need,
                nicknameDraft: need ? '' : (u && u.nickname) || ''
              })
              if (!need) {
                wx.showToast({ title: '登录成功' })
                loginGate.close(true)
              }
            },
            () => {
              this.setData({ busy: false, busyLate: false })
              loginGate.close(true)
            }
          )
        },
        (err) => {
          if (this._timer) clearTimeout(this._timer)
          this.setData({
            busy: false,
            busyLate: false,
            error: (err && err.detail) || '登录失败'
          })
        }
      )
    },
    onNickInput(e) {
      this.setData({ nicknameDraft: (e.detail && e.detail.value) || '' })
    },
    onNickConfirm() {
      const name = (this.data.nicknameDraft || '').trim()
      if (!name) {
        this.setData({ error: '请点输入框使用微信昵称' })
        return
      }
      bridge.updateProfile(
        { nickname: name },
        (me) => {
          const app = getApp()
          if (app && app.globalData) {
            app.globalData.userProfile = Object.assign({}, app.globalData.userProfile || {}, me || {}, {
              nickname: (me && me.nickname) || name,
              need_nickname: false
            })
          }
          wx.showToast({ title: '登录成功' })
          loginGate.close(true)
        },
        () => this.setData({ error: '昵称保存失败' })
      )
    }
  }
})
