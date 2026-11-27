# API 概览

服务：FastAPI，`backend/app`。默认监听配置中的 `host`/`port`（例 `:8900`）。

完整字段以 OpenAPI（`/docs` 非生产）与源码为准；本文只划边界与鉴权。

## 鉴权

| 令牌 | 用途 |
|------|------|
| 学员 JWT | 小程序业务：`Authorization: Bearer` |
| 店员 JWT | 管理端；声明含 `adm`、店角色、可选 `jti` 会话 |

管理端请求在已选门店时自动加查询参数 **`as_store_id`**（登录 / auth-mode / login-ticket 除外）。  
平台端管理员不带该参数；带上则进入门店端（见 [角色与控制台.md](角色与控制台.md)）。

## 前缀分组

| 前缀 | 说明 |
|------|------|
| `/api/admin/*` | 管理后台（受 `admin_console_enabled` 与时段窗约束） |
| `/api/auth/*` · 学员相关 | 登录、资料 |
| `/api/booking*` · rooms · teachers | 历史预约（创建已 410）与教室/教师公开接口 |
| `/api/course-sessions*` | 约课列表 / 详情 / 报名 |
| `/api/chat/threads*` | 门店客服与师生对话 |
| `/api/handouts*` | 学员课件列表与详情 |
| `/api/shop*` · pay · marketing | 商品、支付回调、活动券 |
| `/api/learn*` · rank | 学习与排行 |
| `/api/face/session/*` | 人脸会话中继（不落长期库） |
| `/api/door*` · grants · events | 开门请求、授权、事件；门策略在门店 `door_policy`（点按/识别/或与） |
| `/internal/door/sighting` | 总控上报门口识别目击（AND 模式，TTL 15s） |
| `/internal/*` | 店侧总控出站回调（公网可按出口 IP 收紧） |

## 管理端要点

| 路径 | 说明 |
|------|------|
| `GET /api/admin/auth-mode` | 登录能力与开启时段（界面仅扫码） |
| `POST /api/admin/login` | 非生产内部联调；生产拒绝（仅扫码） |
| `POST /api/admin/dev-login` | 已废弃（404） |
| `POST /api/admin/login` · `wx-login` · `login-ticket` | 登录 |
| `GET /api/admin/me` | 身份与 `console` / 能力位 |
| `GET /api/admin/store-options` | 侧栏全部门店名单（全角色相同） |
| `GET /api/admin/admins/online` | 配置内管理员在线态（平台端） |
| `GET /api/admin/platform-dashboard` | 中控大屏数据（平台端） |
| `GET/POST… /api/admin/stores` · staff · sessions | 门店、店员、会话 |
| 单店业务路由 | 需 `can_store_ops`（已进入门店端） |

平台端依赖使用 `require_platform_console`：已切到门店端时须先回「平台管理员」。

## 支付回调

`POST {wechat_notify_base_url}/api/pay/notify/wechat` — 见 [payment-runbook.md](payment-runbook.md)。

## 相关实现

- 店员主体：`backend/app/security/staff_auth.py`
- 管理路由：`backend/app/routers/admin/`
- 访问控制：`backend/app/services/access_control.py`（若存在）/ 配置窗
