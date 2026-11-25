const bridge = require('../../utils/api')
const cache = require('../../utils/cache')
const geo = require('../../utils/geo')

function mapSections(guide) {
  return (guide || [])
    .filter((g) => g && g.title)
    .map((g) => ({
      title: g.title,
      body: g.body || '',
      image: bridge.mediaUrl(g.image_url || ''),
      latitude: Number(g.latitude || 0),
      longitude: Number(g.longitude || 0),
      locationName: g.location_name || g.title,
      hasLocation: !!(g.has_location || geo.hasCoord(g.latitude, g.longitude))
    }))
}

Page({
  data: { sections: [] },
  onShow() {
    const cached = cache.pubGet('features')
    if (cached && cached.data && cached.data.guide) {
      this.setData({ sections: mapSections(cached.data.guide) })
    }
    bridge.siteFeatures(
      (f) => {
        cache.pubSet('features', f, Date.now() + 60 * 1000)
        this.setData({ sections: mapSections(f.guide) })
      },
      () => {}
    )
  },
  onPreview(e) {
    const src = e.currentTarget.dataset.src
    if (!src) return
    wx.previewImage({ urls: [src], current: src })
  },
  onOpenLoc(e) {
    const d = e.currentTarget.dataset
    geo.openLocation({
      latitude: d.lat,
      longitude: d.lng,
      name: d.name || '',
      address: d.addr || ''
    })
  }
})
