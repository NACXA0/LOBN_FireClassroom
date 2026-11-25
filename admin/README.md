# 消防教室管理后台

React 19 · Radix UI · Lucide · Recharts · Bun · Vite（壳参考 [shadcn-admin](https://github.com/satnaing/shadcn-admin)）

```bash
# 推荐：仓库根转调
cd ../server && ./START.sh    # 启动 → 3 开发 / 4 编译 / 5 导出

npm install
npm run dev      # http://127.0.0.1:5173/admin/ ，API 代理到 :8900
npm run build    # → admin/dist；生产由 server 同进程或 Caddy 挂 /admin/
```

默认店员：`admin` / `admin123`（见云端 `config.yaml`）。
