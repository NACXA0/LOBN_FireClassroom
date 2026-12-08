# 消防教室 · Penpot 设计源

对应小程序源码：`../miniprogram_wechat`  
设计规范：`../docs/小程序设计规范.md` · 页面结构：`../docs/小程序页面结构.md`  
Penpot 上游：https://github.com/penpot/penpot

## 产出物

| 路径 | 说明 |
| --- | --- |
| `fireclassroom.penpot` | 可导入 Penpot 的设计文件（ZIP+JSON v3） |
| `tokens/colors.json` | 与 `style/common.wxss` 对齐的色板源 |
| `scripts/build-penpot.mjs` | 用官方 `@penpot/library` 从界面结构生成 `.penpot` |

## 文件内页面

1. **00 Foundations** — 色板、字号/间距、按钮/门态/课次卡/Chip 组件条  
2. **01 Tab 页** — 消操首页 / 教室 / 我的（含玻璃底栏）  
3. **02 预约与老师** — 约课列表 / 课次详情 / 教师主页 / 登录抽屉  
4. **03 教室扩展** — 本周排班 / 师生聊天 / 课件列表  

画板基准：**390 × 844**（iPhone 逻辑宽）。间距按 `rpx × 390/750` 从现网 wxss 换算。

## 重新生成

```bash
cd LOBN_FireClassroom/miniprogram_wechat_design
npm install
npm run build
```

生成后覆盖同目录 `fireclassroom.penpot`。

## 导入到 Penpot

1. 打开 [Penpot](https://design.penpot.app/) 或自建实例  
2. 项目菜单 → **Import files**  
3. 选择 `fireclassroom.penpot`  
4. 导入完成后可在资源库中看到 `Tokens/Color` 色板  

也可用 Penpot file inspector 校验 ZIP 内 JSON：  
https://help.penpot.app/technical-guide/developer/data-model/penpot-file-format/

## 维护约定

- 改小程序视觉 token 时，同步更新 `tokens/colors.json` 与 `scripts/build-penpot.mjs` 中的 `C`  
- 大改布局后执行 `npm run build` 再提交 `.penpot`  
- 图标在产品内用包内静态图；本设计文件用色块/字形占位  
