# 消防教室预约（LOBN_FireClassroom）

学员微信小程序 + 云端 API + React 管理后台。开门只由办公室总控（Home Assistant）执行。

## 目录

| 路径 | 说明 |
|------|------|
| [START.sh](START.sh) | 唯一入口（开发 / 生产同构） |
| [miniprogram_wechat/](miniprogram_wechat/) | 微信小程序（Tab：消操 / 教室 / 我的；业务页分包）；开发者工具打开此目录 |
| [backend/](backend/) | FastAPI：预约 / 次卡订阅 / 验券 / 门禁 / 排行积分 / 店员 API |
| [frontend_admin/](frontend_admin/) | 管理后台（React · Vite）；生产构建到 `dist/` |
| [deploy/](deploy/) | 公网 / 内网 Caddyfile |
| [docs/](docs/) | 目录约定与操作说明 |
| [dev/](dev/) | 开发辅助说明 |
| [archive/legacy/](archive/legacy/) | 原棋牌室遗留页面，非主路径 |

## 快速启动

```bash
./START.sh
# 启动 → 3) 开发：Vite :5173/admin + API :8900
# 启动 → 4) 编译前端 / 5) 导出生产包（解压即用）
# 生产：有 frontend_admin/dist 时 ./START.sh start 同进程托管 /admin/
```

目录约定（开发 = 生产解压结构）：

```text
LOBN_FireClassroom/START.sh
LOBN_FireClassroom/backend/
LOBN_FireClassroom/frontend_admin/dist/
```

小程序环境：`miniprogram_wechat/config.js`（从 `config.example.js` 复制；`./START.sh` → 环境修复可生成）。  
与后端一样用 **`is_prod`**：`false` 默认连 `baseUrlDev`（本地 :8900），允许设置页改 API；`true` 强制 `baseUrlProd`。  
发版前两边都把 `is_prod` 改为 `true`。  
学员登录：仅 `wx.login` 换 JWT，**无需手机号与账号密码**；可选用微信头像/昵称填写能力。  
老师：管理后台「老师」页维护常驻/空降、排班容量、到岗；首页英雄栏与下一场倒计时。  
购买：次卡 / 订阅一次成单（不做分钟充值）。预约扣权益，席位仍按老师场次容量。  
教室功能：Wi‑Fi、客服多号、指引、打印、学习排行、积分（均可在设置里关闭）。  
店员默认：`admin` / `admin123`（改 `backend/config.yaml` 中 hash）。

更多：[docs/目录与启动.md](docs/目录与启动.md) · [docs/小程序页面结构.md](docs/小程序页面结构.md) · [deploy/](deploy/)
