const bridge = require('../../utils/api')

const KIND = { single: '单选', multi: '多选', judge: '判断' }

Page({
  data: {
    quizId: 0,
    title: '',
    questions: [],
    answers: {},
    busy: false,
    formError: '',
    done: false,
    score: 0,
    total: 0
  },
  onLoad(opt) {
    this.setData({ quizId: Number(opt.id || 0) })
  },
  onShow() {
    if (!this.data.quizId || this.data.done) return
    bridge.learnQuiz(
      this.data.quizId,
      (d) => {
        const questions = ((d && d.questions) || []).map((q) => ({
          ...q,
          kindLabel: KIND[q.kind] || q.kind,
          multi: q.kind === 'multi',
          pickedMap: {}
        }))
        this.setData({ title: (d && d.title) || '测试', questions, answers: {} })
      },
      (err) => {
        const detail = (err && err.detail) || '加载失败'
        if (String(detail).indexOf('套餐') >= 0) {
          wx.showModal({
            title: detail,
            confirmText: '去购买',
            success: (res) => {
              if (res.confirm) wx.navigateTo({ url: '/packageExtra/shop/shop' })
              else wx.navigateBack()
            }
          })
        } else {
          wx.showToast({ title: detail, icon: 'none' })
        }
      }
    )
  },
  onPick(e) {
    const qid = String(e.currentTarget.dataset.qid)
    const oi = Number(e.currentTarget.dataset.oi)
    const multi = !!e.currentTarget.dataset.multi
    const answers = { ...this.data.answers }
    let cur = answers[qid] ? answers[qid].slice() : []
    if (multi) {
      const idx = cur.indexOf(oi)
      if (idx >= 0) cur.splice(idx, 1)
      else cur.push(oi)
    } else {
      cur = [oi]
    }
    answers[qid] = cur
    const questions = this.data.questions.map((q) => {
      if (String(q.id) !== qid) return q
      const pickedMap = {}
      cur.forEach((i) => {
        pickedMap[i] = true
      })
      return { ...q, pickedMap }
    })
    this.setData({ answers, questions, formError: '' })
  },
  onSubmit() {
    if (this.data.busy) return
    this.setData({ busy: true, formError: '' })
    bridge.learnSubmit(
      this.data.quizId,
      this.data.answers,
      (r) => {
        this.setData({
          busy: false,
          done: true,
          score: (r && r.score) || 0,
          total: (r && r.total) || 0
        })
      },
      (err) => {
        this.setData({
          busy: false,
          formError: (err && err.detail) || '交卷失败'
        })
      }
    )
  },
  onBack() {
    wx.navigateBack()
  }
})
