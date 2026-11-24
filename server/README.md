# 消防教室云端 API

uv + Python 3.14 · FastAPI · SQLModel · Pydantic 2 · loguru

职责：交易与授权发件箱 + 店员管理 API。不持有门禁 URL，不存人脸向量。

```bash
./START.sh repair --yes
cp -n config.example.yaml config.yaml
./START.sh start
uv run pytest -q
```

- 学员 JWT：`/api/*`（含 `GET /api/rooms`）
- 店员 JWT（`typ=staff`）：`/api/admin/*`（默认 `admin` / `admin123`）
- 总控 HMAC：`/internal/*`；学员与店员 JWT 均不可冒充
