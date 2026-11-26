# LOBN_FireClassroom 文档索引

云端业务仓：微信小程序 + FastAPI + React 管理后台。店内 HAOS / 刷脸 / 开门见主仓 [docs/](../../docs/README.md)。

## 怎么读

| 你想… | 先看 |
|-------|------|
| 启动开发 / 生产同构 | [目录与启动.md](目录与启动.md) |
| 搞清管理员 / 店长 / 运维、平台端 vs 门店端 | [角色与控制台.md](角色与控制台.md) |
| 管理后台页面与侧栏 | [管理端.md](管理端.md) |
| 改 `config.yaml` / 开关 / 时段 | [配置说明.md](配置说明.md) |
| 小程序 Tab 与分包 | [小程序页面结构.md](小程序页面结构.md) |
| 接口分组与鉴权 | [API概览.md](API概览.md) |
| 示例账号与清 demo | [示例数据.md](示例数据.md) |
| 微信支付上线 | [payment-runbook.md](payment-runbook.md) |

## 与主仓文档的边界

| 主题 | 文档位置 |
|------|----------|
| HAOS 四 App、MQTT、刷脸 Add-on | 主仓 `docs/架构-HAOS四App.md` 等 |
| 人脸帧中继（云端侧） | 主仓 `docs/人脸-SmartCenter-Add-on.md` + 本仓 API 概览 |
| 公网 Caddy | 本仓 [../deploy/README.md](../deploy/README.md) |
| 小程序通用 UI 原则 | 主仓 `docs/小程序设计规范.md`（业务壳以本仓结构为准） |

## 仓内入口

| 路径 | 说明 |
|------|------|
| [../README.md](../README.md) | 仓总览与快速启动 |
| [../START.sh](../START.sh) | 唯一运维入口 |
| [../deploy/README.md](../deploy/README.md) | Caddy / 生产包 |
| [../archive/legacy/README.md](../archive/legacy/README.md) | 棋牌室遗留（非主路径） |
