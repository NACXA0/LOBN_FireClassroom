# 遗留页面说明

已移出消防教室主路径（不再出现在 `app.json` / tabBar），源码暂留便于对照，确认无引用后再物理删除：

- `packageA/`：原棋牌室管理分包（店员后台已改为独立 React 管理端）
- `ktv/`、`game/`、`inventory/`：KTV / 游戏 / 库存
- 根目录 `pages/` 下未列入 `app.json` 的门店、蓝牙锁、NFC、地图多门店等页面

主路径（对接自建云端）：预约、订单、开门请求、时长卡、券核销、人脸录入。
管理后台：`../admin/`（`https://fireclassroom.aleedu.com/admin/`）。
