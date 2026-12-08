# 消防教室预约（LOBN_FireClassroom）

学员微信小程序 + 云端 API + React 管理后台。开门只由办公室总控（Home Assistant / ESPHome）执行；刷脸采集帧经本云端**中继**到店内 SmartOffice，云端不落长期照片。

**文档入口**：[docs/README.md](docs/README.md)（云端业务）· 主仓店内：[../docs/README.md](../docs/README.md)

店内部署（HA / Frigate / 硬件 / Add-on）：主仓 **[部署体系.md](../docs/部署体系.md)**。  
人脸中继与店内工作台：[SmartOffice.md](../docs/SmartOffice.md) · 本机联调店侧：[开发工作流.md](../docs/开发工作流.md)。

## 目录

| 路径 | 说明 |
|------|------|
| [START.sh](START.sh) | 唯一入口（开发 / 生产同构） |
| [miniprogram_wechat/](miniprogram_wechat/) | 微信小程序（Tab：消操开门首页 / 教室 / 我的；业务页分包） |
| [miniprogram_wechat_design/](miniprogram_wechat_design/) | 小程序 Penpot 设计源（`fireclassroom.penpot`，可导入 [Penpot](https://github.com/penpot/penpot)） |
| [backend/](backend/) | FastAPI：预约 / 次卡订阅 / 验券 / 门禁队列 / 人脸会话中继 / 排行积分 |
| [frontend_admin/](frontend_admin/) | 管理后台（React · Vite）；生产构建到 `dist/` |
| [deploy/](deploy/) | 公网 / 内网 Caddyfile |
| [docs/](docs/) | **本仓文档体系**（启动、角色、管理端、配置、API…） |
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
与后端一样用 **`is_prod`**：`false` 默认连 `baseUrlDev`（本地 :8900）；`true` 强制 `baseUrlProd`。发版前两边都改为 `true`。

学员登录：仅 `wx.login` 换 JWT。老师、商品、活动、发票等在**门店端**维护。  
管理端控制台：**平台端** / **门店端** / **教师控制台**。鉴权与生产一致：**必须登录**，界面仅微信扫码，无开发入口。详见 [docs/角色与控制台.md](docs/角色与控制台.md)。

支付配置：[docs/payment-runbook.md](docs/payment-runbook.md)。  
人脸录入：`packageUser/faceEnroll` → `/api/face/session/*`。

联调示例账号（仅 API：`POST /api/admin/login`，管理端 UI 不展示）：

| 身份 | 登录名 / 手机号 | 权限 |
|------|-----------------|------|
| 全集 | `admin` / **13000000001** | 管理员 + 店长 + 运维 + 教师；侧栏切换平台 / 门店 / 教师控制台 |
| 店长 | `manager` / 13800000002 | 南城（及北城）店务 |
| 运维 | `ops` / 13800000003 | 南城现场；不可改价 |
| 教师 | `teacher` / 13800000004 | 仅教师控制台 |

生产店员：微信扫码；`admin_phones` 为平台管理员。清示例：[docs/示例数据.md](docs/示例数据.md)。

更多：[docs/目录与启动.md](docs/目录与启动.md) · [docs/管理端.md](docs/管理端.md) · [docs/小程序页面结构.md](docs/小程序页面结构.md) · [deploy/](deploy/)
