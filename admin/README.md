# 消防教室管理后台

React 19 · Radix UI · Lucide · Recharts · Bun · Vite（壳参考 [shadcn-admin](https://github.com/satnaing/shadcn-admin)）

```bash
bun install
bun run dev      # http://127.0.0.1:5173/admin/ ，API 代理到 :8900
bun run build    # 产物 dist/，由 Caddy 挂到 /admin/
```

默认店员：`admin` / `admin123`（见云端 `config.yaml`）。
