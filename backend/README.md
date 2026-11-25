# 消防教室云端（backend）

FastAPI：预约 / 时长账本 / 券 / 授权发件箱 / 店员管理 API。

请从仓库根使用 `./START.sh`（勿在本目录另起入口）。

```bash
# 仓库根
./START.sh repair
./START.sh start|dev|test
```

- 店员 JWT（`typ=staff`）：`/api/admin/*`（默认 `admin` / `admin123`）
- 总控 HMAC：`/internal/*`
- 有 `../frontend_admin/dist` 时同进程托管 `/admin/`
