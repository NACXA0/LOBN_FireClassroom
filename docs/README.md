# 文档索引 · LOBN_FireClassroom（云端业务）

> 仓总览：[../README.md](../README.md)  
> 本目录只写：**微信小程序 · FastAPI · React 管理后台 · 支付 · 配置**。  
> 店内 HAOS / 刷脸 Add-on / 开门 / 固件 → 主仓 [docs/](../../docs/README.md)。

## 怎么读

| 你想… | 先看 |
|-------|------|
| 启动开发 / 生产同构 | [目录与启动.md](目录与启动.md) |
| 管理员 / 店长 / 运维；平台端 vs 门店端 | [角色与控制台.md](角色与控制台.md) |
| 管理后台页面与侧栏 | [管理端.md](管理端.md) |
| 管理端壳层与信息架构 | [管理端页面设计规范.md](管理端页面设计规范.md) |
| 改 `config.yaml` / 开关 / 时段 | [配置说明.md](配置说明.md) |
| 小程序 Tab 与分包 | [小程序页面结构.md](小程序页面结构.md) |
| 小程序 UI 原则 | [小程序设计规范.md](小程序设计规范.md) |
| 接口分组与鉴权 | [API概览.md](API概览.md) |
| 示例账号与清 demo | [示例数据.md](示例数据.md) |
| 微信支付上线 | [payment-runbook.md](payment-runbook.md) |

## 文档地图

| 分组 | 文档 |
|------|------|
| **启动与配置** | [目录与启动.md](目录与启动.md) · [配置说明.md](配置说明.md) · [示例数据.md](示例数据.md) |
| **角色与后台** | [角色与控制台.md](角色与控制台.md) · [管理端.md](管理端.md) · [管理端页面设计规范.md](管理端页面设计规范.md) |
| **小程序** | [小程序页面结构.md](小程序页面结构.md) · [小程序设计规范.md](小程序设计规范.md) |
| **API · 支付** | [API概览.md](API概览.md) · [payment-runbook.md](payment-runbook.md) |

## 与主仓的边界

| 主题 | 写在哪 |
|------|--------|
| HAOS 四 App、MQTT、刷脸 Add-on、开门、RFID | 主仓 `docs/`（[索引](../../docs/README.md)） |
| 人脸帧**中继**（云端 API 侧） | 本仓 [API概览.md](API概览.md) + 主仓 [人脸-SmartCenter-Add-on.md](../../docs/人脸-SmartCenter-Add-on.md) |
| 公网 Caddy / 生产包 | 本仓 [../deploy/README.md](../deploy/README.md) |
| 本机联调店侧 Add-on | 主仓 [开发工作流.md](../../docs/开发工作流.md) |

## 仓内入口

| 路径 | 说明 |
|------|------|
| [../README.md](../README.md) | 仓总览与快速启动 |
| [../START.sh](../START.sh) | 唯一运维入口 |
| [../deploy/README.md](../deploy/README.md) | Caddy / 生产包 |
| [../archive/legacy/README.md](../archive/legacy/README.md) | 棋牌室遗留（非主路径） |
