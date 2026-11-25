# 开发

统一入口（仓库根）：

```bash
./START.sh dev          # 后端热重载 + Vite 管理端
./START.sh test         # backend pytest
./START.sh build        # 编译 frontend_admin → dist
./START.sh diagnose     # 环境检测
```

## 后端

```bash
cd backend
uv sync
uv run pytest -q
uv run uvicorn app.main:app --reload --port 8900
```

配置：`backend/config.yaml`（可从 `config.example.yaml` 复制）。

## 管理前端

```bash
cd frontend_admin
npm install
npm run dev     # :5173/admin/
npm run build   # → dist/
```

## 小程序

微信开发者工具 → 导入项目 → 选择 `miniprogram_wechat/`。  
本地 API：`wx.setStorageSync('baseUrl', 'http://127.0.0.1:8900')`。

Vant 已落在 `miniprogram_wechat/miniprogram_npm/@vant/weapp/`；若需重建：

```bash
cd miniprogram_wechat
npm install
# 开发者工具：工具 → 构建 npm
```
