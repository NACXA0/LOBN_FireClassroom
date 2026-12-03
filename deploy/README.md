# 部署

业务配置、角色与启动说明见 [../docs/README.md](../docs/README.md)。

Caddy 配置与生产目录约定（与开发同构）：

```text
LOBN_FireClassroom/
  START.sh
  backend/                 # FastAPI :8900
  frontend_admin/dist/     # 管理后台静态（URL 仍为 /admin/）
  deploy/
```

## 公网（云服务器）

- 现网 ECS：`Caddyfile.ecs` → `/etc/caddy/Caddyfile`
  - `exam.aleedu.com`：HTTPS → `:3001`（`/_event` WebSocket、`/_upload`、本体；path 顺序固定）
  - `fireclassroom.nacxa.top`：**仅 HTTPS**（`tls internal` 源站 → `:8900`；公网证书由 ESA 终结；安全组须放行 443）
- 正式域名模板：`Caddyfile.public`（`fireclassroom.aleedu.com`）
- 也可不经 Caddy 静态托管：有 `frontend_admin/dist` 时 `./START.sh start` 由 API 同进程挂 `/admin/`
- 办公室不对云端开入站；总控主动 HTTPS 出站
- 可选环境变量 `OFFICE_EGRESS_IP`（办公室出口 IP/CIDR）收紧 `/internal/*`

```bash
sudo cp Caddyfile.ecs /etc/caddy/Caddyfile && sudo systemctl reload caddy
# 或本地：caddy run --config Caddyfile.public
```

## 内网（办公室）

终态店内为 **HAOS 四 App**（见主仓 `docs/架构-HAOS四App.md`），不经自研 SmartCCTV。

| 域名 | 上游 |
|------|------|
| `smartcenter.lobn`（或 HAOS 主机名） | Home Assistant `:8123` |
| Frigate / sidecar | Supervisor 内网端口（iframe；勿再配 `cctv.lobn`） |
| `fireclassroom.lobn` | 反代公网（排障用） |

感知与开门走 **MQTT**（`frigate/#`、`business/#`、`home/#`），不是旧 `POST …/lobn_office/events` CCTV HMAC。

## 生产包

在源码仓执行 `./START.sh` → 编译前端 → 导出生产包，得到 `export/LOBN_FireClassroom.zip`。  
解压后目录与上表一致，`cd LOBN_FireClassroom && ./START.sh` 即可修复环境并启动。
