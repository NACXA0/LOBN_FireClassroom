/**
 * 小程序环境配置（与 backend/config.yaml 的 is_prod 对齐）
 *
 * 用法：
 *   cp config.example.js config.js
 *   按本机改 is_prod / baseUrl
 *
 * is_prod: false → 开发：默认连本地 API，允许 storage 覆盖 baseUrl
 * is_prod: true  → 生产：固定生产 baseUrl，忽略 storage 覆盖
 */
module.exports = {
  // 与后端 config.yaml 的 is_prod 同语义；发版前改为 true
  is_prod: false,

  appName: '消防教室',

  // 生产 API（is_prod=true 时强制使用）
  // 临时域名：仅 HTTPS（Caddy tls + ESA 终结公网证书）
  baseUrlProd: 'https://fireclassroom.nacxa.top',

  // 开发 API（is_prod=false 时默认；真机调试可改成电脑局域网 IP）
  baseUrlDev: 'http://127.0.0.1:8900',

  // 公共媒体 ESA/CDN 根（空则走 baseUrl）；可被站点 features.media_public_base 覆盖
  mediaPublicBase: '',

  // 仅开发：允许 wx.setStorageSync('baseUrl', '...') 临时改地址
  allowBaseUrlOverride: true
}
