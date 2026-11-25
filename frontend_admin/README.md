# 管理后台（frontend_admin）

React 19 · Radix UI · Lucide · Recharts · Vite（壳参考 shadcn-admin）

```bash
# 推荐从仓库根
../START.sh dev      # http://127.0.0.1:5173/admin/ ，API 代理到 :8900
../START.sh build    # → frontend_admin/dist；生产由 backend 同进程或 Caddy 挂 /admin/

# 或本目录
npm run dev
npm run build
```

默认店员：`admin` / `admin123`（见云端 `backend/config.yaml`）。
