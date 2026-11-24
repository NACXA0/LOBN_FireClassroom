# 消防教室预约（LOBN_FireClassroom）

学员微信小程序 + 云端 API + React 管理后台。开门只由办公室总控（Home Assistant）执行。

## 目录

| 路径 | 说明 |
|------|------|
| 本目录（小程序） | 微信开发者工具打开；`baseUrl` 默认 `https://fireclassroom.aleedu.com` |
| [server/](server/) | FastAPI 云端：预约 / 时长 / 券 / 授权发件箱 / 店员管理 API |
| [admin/](admin/) | 管理后台（React 19 · Radix · Lucide · Recharts · Bun） |
| [deploy/](deploy/) | 公网 / 内网 Caddyfile |
| [legacy/](legacy/) | 原棋牌室遗留页面，已移出主路径 |

## 快速启动

```bash
./START.sh                          # 转调 server/
cd server && ./START.sh repair --yes && cp -n config.example.yaml config.yaml && ./START.sh start
cd admin && bun install && bun run dev   # http://127.0.0.1:5173/admin/
```

本地调试小程序：`wx.setStorageSync('baseUrl', 'http://127.0.0.1:8900')`

店员默认：`admin` / `admin123`（改 `server/config.yaml` 中 hash）。
