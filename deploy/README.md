# 部署

## 公网（云服务器）

- 域名：`fireclassroom.aleedu.com`
- `Caddyfile.public`：TLS + `/api` `/internal` → FastAPI `:8900`，`/admin` → `admin/dist`
- 总控 `cloud_base_url` = `https://fireclassroom.aleedu.com`
- 办公室不对云端开入站；总控主动 HTTPS 出站
- 可选环境变量 `OFFICE_EGRESS_IP`（办公室出口 IP/CIDR）收紧 `/internal/*`

## 内网（办公室）

| 域名 | 上游 |
|------|------|
| `smartcenter.lobn` | Home Assistant `:8123` |
| `cctv.lobn` | SmartCCTV |
| `fireclassroom.lobn` | 反代公网（排障用） |

监控事件 URL 示例：`http://smartcenter.lobn:8123/api/lobn_office/events`（若 Caddy 已反代 80，可省略端口）。
