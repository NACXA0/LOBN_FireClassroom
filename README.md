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
./START.sh                          # 转调 server/START.sh
# 菜单 → 启动 → 3) 开发：Vite :5173/admin + API :8900
# 菜单 → 启动 → 4) 编译前端 / 5) 导出 backend.zip + frontend.zip（不编译）
# 生产：有 admin/dist 时 ./START.sh start 同进程托管 /admin/
```

目录约定（开发=生产）：`server/` + `admin/dist/`。导出包解压后保持该结构。

本地调试小程序：`wx.setStorageSync('baseUrl', 'http://127.0.0.1:8900')`

店员默认：`admin` / `admin123`（改 `server/config.yaml` 中 hash）。
