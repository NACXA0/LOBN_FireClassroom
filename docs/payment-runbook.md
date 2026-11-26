# 微信支付与示例数据 Runbook

## 商户配置

在 `backend/config.yaml`（或 `LOBN_` 环境变量）配置：

| 项 | 说明 |
|----|------|
| `wechat_appid` | 小程序 AppID |
| `wechat_mch_id` | 商户号 |
| `wechat_mch_serial_no` | 商户 API 证书序列号 |
| `wechat_apiv3_key` | APIv3 密钥（32 字节） |
| `wechat_mch_private_key_path` | `apiclient_key.pem` 绝对路径 |
| `wechat_notify_base_url` | 公网 API 根，如 `https://fireclassroom.aleedu.com` |
| `simulate_payment` | **生产必须 false** |
| `is_prod` / `app_env` | 生产时强制校验商户凭证齐全 |

回调地址：`{wechat_notify_base_url}/api/pay/notify/wechat`

## 证书轮换

1. 商户平台下载新证书，更新 `wechat_mch_serial_no` 与私钥路径。
2. 滚动重启 API 进程；旧证书失效前保留 overlap。
3. 用一笔小额沙箱/真实单验证下单与退款。

## 对账失败

维护任务会：

- 关闭超时未付订单
- 对 `paid` 但未发权益的订单补发
- 查询 `refunding` 退款单并落账

若仍失败：查日志中微信 APIv3 响应，核对商户单号 `wx_out_trade_no` / `out_refund_no`。

## 示例数据清除

开发会注入带 `is_demo` /「【示例】」前缀的商品与活动。详见 [示例数据.md](示例数据.md)。

上线前：

```bash
cd backend && uv run python scripts/purge_demo.py
```

清除走 **START.sh / 脚本**，不在管理端运维页提供 purge。生产环境接口拒绝 purge。

## 相关

- [配置说明.md](配置说明.md)
- [目录与启动.md](目录与启动.md)
