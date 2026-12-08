/**
 * 从消防教室微信小程序当前界面生成可导入的 .penpot 文件。
 * 源码对照：miniprogram_wechat（style/common.wxss + Tab / 约课 / 老师 / 聊天）
 *
 * 画板基准：390 × 844（iPhone 逻辑宽），rpx → px 按 390/750 ≈ 0.52
 */
import * as penpot from '@penpot/library';
import { createWriteStream } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Writable } from 'node:stream';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const OUT = path.join(ROOT, 'fireclassroom.penpot');

/** @type {const} */
const C = {
  bg: '#f2f7fc',
  washTop: '#c9daf0',
  washMid: '#e0edf7',
  surface: '#ffffff',
  surfaceHigh: '#eef3f9',
  blue: '#3b6fd9',
  blueSoft: '#eef3fc',
  blueDeep: '#2456b8',
  red: '#d98472',
  redSoft: '#fff3f0',
  ink: '#1c2434',
  muted: '#5a6578',
  mutedStrong: '#4a5263',
  hint: '#8b95a7',
  line: '#e9edf4',
  danger: '#c94a4a',
  ok: '#0f7a4a',
  okSoft: '#e8f8ef',
  warn: '#b45309',
  warnSoft: '#fff7ed',
  glassPill: '#d6e4ff',
};

const W = 390;
const H = 844;
const GUTTER = 16;
const R_CARD = 12;
const R_LG = 16;
const R_PILL = 999;

/**
 * @param {string} color
 * @param {number} [opacity]
 */
function fills(color, opacity = 1) {
  return [{ fillColor: color, fillOpacity: opacity }];
}

/**
 * @param {object} opts
 */
function strokeLine(opts = {}) {
  return [
    {
      strokeColor: opts.color || C.line,
      strokeOpacity: opts.opacity ?? 1,
      strokeWidth: opts.width ?? 1,
      strokeStyle: 'solid',
      strokeAlignment: opts.align || 'inner',
    },
  ];
}

function softShadow() {
  return [
    {
      style: 'drop-shadow',
      color: { color: C.ink, opacity: 0.06 },
      offsetX: 0,
      offsetY: 6,
      blur: 16,
      spread: 0,
    },
  ];
}

function glassShadow() {
  return [
    {
      style: 'drop-shadow',
      color: { color: '#244882', opacity: 0.16 },
      offsetX: 0,
      offsetY: 8,
      blur: 18,
      spread: 0,
    },
  ];
}

/**
 * @param {import('@penpot/library').BuildContext} ctx
 * @param {object} p
 */
function rect(ctx, p) {
  const radius = p.r ?? 0;
  ctx.addRect({
    name: p.name,
    x: p.x,
    y: p.y,
    width: p.w,
    height: p.h,
    fills: p.fills ?? fills(C.surface),
    strokes: p.strokes,
    shadow: p.shadow,
    r1: p.r1 ?? radius,
    r2: p.r2 ?? radius,
    r3: p.r3 ?? radius,
    r4: p.r4 ?? radius,
    opacity: p.opacity,
  });
}

/**
 * @param {import('@penpot/library').BuildContext} ctx
 * @param {object} p
 */
function label(ctx, p) {
  ctx.addText({
    name: p.name,
    x: p.x,
    y: p.y,
    width: p.w,
    height: p.h,
    content: p.text,
    fontSize: String(p.size ?? 17),
    fontWeight: String(p.weight ?? '400'),
    fontFamily: p.fontFamily || 'sourcesanspro',
    fills: fills(p.color || C.ink, p.opacity ?? 1),
    growType: 'fixed',
  });
}

/**
 * @param {import('@penpot/library').BuildContext} ctx
 * @param {string} name
 * @param {number} x
 * @param {number} y
 * @param {number} w
 * @param {number} h
 * @param {Array} boardFills
 * @param {() => void} build
 */
function board(ctx, name, x, y, w, h, boardFills, build) {
  ctx.addBoard({
    name,
    x,
    y,
    width: w,
    height: h,
    fills: boardFills,
  });
  build();
  ctx.closeBoard();
}

/** 状态栏 + 胶囊占位 */
function statusChrome(ctx, title) {
  rect(ctx, {
    name: 'Status Bar',
    x: 0,
    y: 0,
    w: W,
    h: 54,
    fills: fills(C.washTop, 0.35),
  });
  label(ctx, {
    name: 'Time',
    x: 24,
    y: 18,
    w: 64,
    h: 18,
    text: '9:41',
    size: 14,
    weight: '600',
  });
  rect(ctx, {
    name: 'Capsule',
    x: W - 108,
    y: 16,
    w: 88,
    h: 28,
    r: R_PILL,
    fills: fills('#000000', 0.08),
  });
  if (title) {
    label(ctx, {
      name: 'Nav Title',
      x: 80,
      y: 58,
      w: W - 160,
      h: 28,
      text: title,
      size: 17,
      weight: '600',
    });
  }
}

/** 圆形玻璃返回 */
function glassBack(ctx, title) {
  statusChrome(ctx);
  rect(ctx, {
    name: 'Back',
    x: 14,
    y: 54,
    w: 32,
    h: 32,
    r: 16,
    fills: fills(C.surface, 0.92),
    shadow: softShadow(),
  });
  label(ctx, {
    name: 'Back Mark',
    x: 14,
    y: 58,
    w: 32,
    h: 24,
    text: '‹',
    size: 22,
    weight: '700',
    color: C.blueDeep,
  });
  if (title) {
    label(ctx, {
      name: 'Float Title',
      x: 80,
      y: 58,
      w: 200,
      h: 28,
      text: title,
      size: 17,
      weight: '600',
    });
  }
}

/** Tab：消操 / 教室 / 我的 */
function classroomDock(ctx, selected = 0) {
  const dockY = H - 86;
  const capX = 24;
  const capW = W - 48;
  const capH = 60;
  const tabW = (capW - 8) / 3;
  const tabs = ['消操', '教室', '我的'];

  rect(ctx, {
    name: 'Dock Capsule',
    x: capX,
    y: dockY,
    w: capW,
    h: capH,
    r: R_PILL,
    fills: fills(C.surface, 0.92),
    strokes: strokeLine({ color: '#ffffff', width: 1.5 }),
    shadow: glassShadow(),
  });

  const pillX = capX + 4 + selected * tabW;
  rect(ctx, {
    name: 'Dock Pill',
    x: pillX,
    y: dockY + 4,
    w: tabW,
    h: capH - 8,
    r: R_PILL,
    fills: fills(C.glassPill),
  });

  tabs.forEach((tab, index) => {
    const on = index === selected;
    label(ctx, {
      name: `Dock Tab ${tab}`,
      x: capX + 4 + index * tabW,
      y: dockY + 20,
      w: tabW,
      h: 22,
      text: tab,
      size: 13,
      weight: on ? '700' : '500',
      color: on ? C.blueDeep : C.hint,
    });
  });
}

function buildFoundations(ctx) {
  ctx.addPage({ name: '00 Foundations' });

  board(ctx, 'Color Tokens', 0, 0, 960, 640, fills('#f7f9fc'), () => {
    label(ctx, {
      name: 'Title',
      x: 32,
      y: 28,
      w: 480,
      h: 32,
      text: '消防教室 · 色板',
      size: 24,
      weight: '700',
    });
    label(ctx, {
      name: 'Sub',
      x: 32,
      y: 64,
      w: 700,
      h: 22,
      text: '对齐 style/common.wxss；6 偏白 : 3 蓝 : 1 红；美术红不作按钮底',
      size: 14,
      color: C.muted,
    });

    const swatches = [
      ['bg', C.bg],
      ['wash-top', C.washTop],
      ['surface', C.surface],
      ['blue', C.blue],
      ['blue-deep', C.blueDeep],
      ['blue-soft', C.blueSoft],
      ['red', C.red],
      ['ink', C.ink],
      ['muted', C.muted],
      ['hint', C.hint],
      ['line', C.line],
      ['danger', C.danger],
      ['ok', C.ok],
      ['warn', C.warn],
      ['glass-pill', C.glassPill],
      ['red-soft', C.redSoft],
    ];
    swatches.forEach(([name, color], index) => {
      const col = index % 8;
      const row = Math.floor(index / 8);
      const x = 32 + col * 112;
      const y = 120 + row * 140;
      rect(ctx, {
        name: `Swatch ${name}`,
        x,
        y,
        w: 96,
        h: 72,
        r: 12,
        fills: fills(color),
        strokes: strokeLine(),
      });
      label(ctx, {
        name: `SwatchL ${name}`,
        x,
        y: y + 80,
        w: 96,
        h: 36,
        text: `${name}\n${color}`,
        size: 11,
        color: C.muted,
      });
    });
  });

  board(ctx, 'Type & Spacing', 1000, 0, 720, 640, fills('#f7f9fc'), () => {
    label(ctx, {
      name: 'Type Title',
      x: 32,
      y: 28,
      w: 400,
      h: 32,
      text: '字号 / 圆角 / 间距',
      size: 24,
      weight: '700',
    });
    const types = [
      ['Large Title 20', 20, '700'],
      ['Title 17', 17, '700'],
      ['Headline 17', 17, '600'],
      ['Body 17', 17, '400'],
      ['Callout 15', 15, '400'],
      ['Sub 14', 14, '400'],
      ['Footnote 13', 13, '400'],
      ['Caption 12', 12, '400'],
    ];
    types.forEach(([name, size, weight], index) => {
      label(ctx, {
        name: name,
        x: 32,
        y: 88 + index * 36,
        w: 360,
        h: 28,
        text: `${name} · 消防教室约课`,
        size,
        weight,
      });
    });

    [4, 8, 12, 16, 24, 32].forEach((sp, index) => {
      rect(ctx, {
        name: `sp ${sp}`,
        x: 440,
        y: 100 + index * 48,
        w: sp * 4,
        h: 24,
        r: 4,
        fills: fills(C.blueSoft),
      });
      label(ctx, {
        name: `spL ${sp}`,
        x: 580,
        y: 100 + index * 48,
        w: 100,
        h: 24,
        text: `${sp}px`,
        size: 13,
        color: C.muted,
      });
    });
  });

  board(ctx, 'Components', 1760, 0, 720, 920, fills(C.bg), () => {
    label(ctx, {
      name: 'Comp Title',
      x: 32,
      y: 28,
      w: 400,
      h: 32,
      text: '组件条',
      size: 24,
      weight: '700',
    });

    rect(ctx, {
      name: 'Btn Primary',
      x: 32,
      y: 90,
      w: 280,
      h: 48,
      r: 14,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Btn Primary L',
      x: 32,
      y: 104,
      w: 280,
      h: 24,
      text: '主按钮 · 报名',
      size: 16,
      weight: '600',
      color: '#ffffff',
    });

    rect(ctx, {
      name: 'Btn Ghost',
      x: 328,
      y: 90,
      w: 160,
      h: 48,
      r: 14,
      fills: fills(C.surface),
      strokes: strokeLine({ color: C.blue, width: 1.5 }),
    });
    label(ctx, {
      name: 'Btn Ghost L',
      x: 328,
      y: 104,
      w: 160,
      h: 24,
      text: '次按钮',
      size: 16,
      weight: '600',
      color: C.blueDeep,
    });

    rect(ctx, {
      name: 'Btn Danger',
      x: 508,
      y: 90,
      w: 160,
      h: 48,
      r: 14,
      fills: fills(C.redSoft),
      strokes: strokeLine({ color: C.danger }),
    });
    label(ctx, {
      name: 'Btn Danger L',
      x: 508,
      y: 104,
      w: 160,
      h: 24,
      text: '删除',
      size: 16,
      weight: '600',
      color: C.danger,
    });

    // door states
    label(ctx, {
      name: 'Door States Title',
      x: 32,
      y: 170,
      w: 200,
      h: 22,
      text: '门禁圆态',
      size: 15,
      weight: '600',
      color: C.muted,
    });
    const doors = [
      ['关门', C.surface, C.blue, C.blue],
      ['开门', C.blue, C.blue, '#ffffff'],
      ['故障', C.redSoft, C.danger, C.danger],
    ];
    doors.forEach(([name, bg, border, ink], index) => {
      const x = 32 + index * 120;
      rect(ctx, {
        name: `Door ${name}`,
        x,
        y: 204,
        w: 88,
        h: 88,
        r: 44,
        fills: fills(bg),
        strokes: strokeLine({ color: border, width: 3 }),
      });
      label(ctx, {
        name: `DoorL ${name}`,
        x,
        y: 234,
        w: 88,
        h: 24,
        text: name,
        size: 14,
        weight: '600',
        color: ink,
      });
      label(ctx, {
        name: `DoorName ${name}`,
        x,
        y: 300,
        w: 88,
        h: 18,
        text: name,
        size: 12,
        color: C.muted,
      });
    });

    // session card
    rect(ctx, {
      name: 'Session Card',
      x: 32,
      y: 340,
      w: 640,
      h: 108,
      r: R_CARD,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Session Title',
      x: 48,
      y: 356,
      w: 360,
      h: 24,
      text: '消操实操 · 周六上午',
      size: 16,
      weight: '600',
    });
    label(ctx, {
      name: 'Session Meta',
      x: 48,
      y: 386,
      w: 360,
      h: 20,
      text: '周六 09:00–11:00 · 南城店',
      size: 13,
      color: C.muted,
    });
    rect(ctx, {
      name: 'Chip Mode',
      x: 48,
      y: 414,
      w: 56,
      h: 22,
      r: 6,
      fills: fills(C.blueSoft),
    });
    label(ctx, {
      name: 'Chip Mode L',
      x: 48,
      y: 416,
      w: 56,
      h: 18,
      text: '面授',
      size: 11,
      weight: '600',
      color: C.blueDeep,
    });
    label(ctx, {
      name: 'Remain',
      x: 560,
      y: 376,
      w: 88,
      h: 24,
      text: '余 6',
      size: 14,
      weight: '600',
      color: C.blueDeep,
    });

    // empty
    rect(ctx, {
      name: 'Empty Card',
      x: 32,
      y: 480,
      w: 320,
      h: 160,
      r: R_LG,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    rect(ctx, {
      name: 'Empty Mark',
      x: 152,
      y: 510,
      w: 80,
      h: 40,
      r: 12,
      fills: fills(C.surfaceHigh),
    });
    label(ctx, {
      name: 'Empty Title',
      x: 52,
      y: 566,
      w: 280,
      h: 24,
      text: '本店暂无可报名课次',
      size: 15,
      weight: '600',
    });
    label(ctx, {
      name: 'Empty Desc',
      x: 52,
      y: 594,
      w: 280,
      h: 20,
      text: '开放时段可联系客服到店',
      size: 13,
      color: C.muted,
    });

    // chips
    ['面授', '王老师', '待签到', '已签到'].forEach((chip, index) => {
      const x = 380 + (index % 2) * 110;
      const y = 500 + Math.floor(index / 2) * 48;
      const on = index === 0 || index === 3;
      rect(ctx, {
        name: `Chip ${chip}`,
        x,
        y,
        w: 96,
        h: 32,
        r: R_PILL,
        fills: fills(on ? (index === 3 ? C.okSoft : C.blueSoft) : C.surfaceHigh),
      });
      label(ctx, {
        name: `ChipL ${chip}`,
        x,
        y: y + 6,
        w: 96,
        h: 20,
        text: chip,
        size: 12,
        weight: '600',
        color: index === 3 ? C.ok : on ? C.blueDeep : C.muted,
      });
    });
  });

  ctx.closePage();
}

function buildHome(ctx, originX) {
  board(ctx, '消操 Home', originX, 0, W, H, fills(C.bg), () => {
    // store bar + wash
    rect(ctx, {
      name: 'Wash',
      x: 0,
      y: 0,
      w: W,
      h: 360,
      fills: fills(C.washTop),
    });
    rect(ctx, {
      name: 'Wash Fade',
      x: 0,
      y: 220,
      w: W,
      h: 140,
      fills: fills(C.bg),
    });
    statusChrome(ctx);
    label(ctx, {
      name: 'Store',
      x: GUTTER,
      y: 58,
      w: 200,
      h: 28,
      text: '南城店 ▾',
      size: 17,
      weight: '600',
    });

    // door circle
    const doorSize = 168;
    const doorX = (W - doorSize) / 2;
    const doorY = 110;
    rect(ctx, {
      name: 'Door Circle',
      x: doorX,
      y: doorY,
      w: doorSize,
      h: doorSize,
      r: doorSize / 2,
      fills: fills(C.surface, 0),
      strokes: strokeLine({ color: C.blue, width: 3.5 }),
    });
    label(ctx, {
      name: 'Door State',
      x: doorX,
      y: doorY + 68,
      w: doorSize,
      h: 28,
      text: '关门',
      size: 22,
      weight: '700',
      color: C.blue,
    });
    label(ctx, {
      name: 'Door Label',
      x: doorX,
      y: doorY + doorSize + 10,
      w: doorSize,
      h: 22,
      text: '教室门',
      size: 14,
      weight: '600',
    });
    label(ctx, {
      name: 'Door Hint',
      x: doorX,
      y: doorY + doorSize + 32,
      w: doorSize,
      h: 18,
      text: '点按开门 · 刷脸也可',
      size: 12,
      color: C.muted,
    });

    // tiles
    const tiles = [
      ['约', '约课'],
      ['服', '客服'],
      ['指', '指引'],
      ['Wi', 'Wi-Fi'],
    ];
    tiles.forEach(([glyph, name], index) => {
      const x = GUTTER + index * ((W - GUTTER * 2) / 4);
      const tileW = (W - GUTTER * 2) / 4 - 8;
      rect(ctx, {
        name: `Tile ${name}`,
        x: x + 4,
        y: 370,
        w: tileW,
        h: 72,
        r: 12,
        fills: fills(C.surface),
        shadow: softShadow(),
      });
      label(ctx, {
        name: `TileG ${name}`,
        x: x + 4,
        y: 380,
        w: tileW,
        h: 24,
        text: glyph,
        size: 16,
        weight: '700',
        color: C.blueDeep,
      });
      label(ctx, {
        name: `TileL ${name}`,
        x: x + 4,
        y: 408,
        w: tileW,
        h: 20,
        text: name,
        size: 13,
        weight: '600',
      });
    });

    // status cards
    const cardW = (W - GUTTER * 2 - 12) / 2;
    rect(ctx, {
      name: 'Room Card',
      x: GUTTER,
      y: 460,
      w: cardW,
      h: 108,
      r: R_CARD,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Room K',
      x: GUTTER + 14,
      y: 474,
      w: 80,
      h: 18,
      text: '教室',
      size: 12,
      color: C.muted,
    });
    label(ctx, {
      name: 'Room V',
      x: GUTTER + 14,
      y: 498,
      w: cardW - 28,
      h: 24,
      text: '王老师在场',
      size: 16,
      weight: '700',
    });
    label(ctx, {
      name: 'Room S',
      x: GUTTER + 14,
      y: 528,
      w: cardW - 28,
      h: 18,
      text: '今日 14:00 有课',
      size: 12,
      color: C.muted,
    });

    rect(ctx, {
      name: 'Pack Card',
      x: GUTTER + cardW + 12,
      y: 460,
      w: cardW,
      h: 108,
      r: R_CARD,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Pack K',
      x: GUTTER + cardW + 26,
      y: 474,
      w: 80,
      h: 18,
      text: '套餐',
      size: 12,
      color: C.muted,
    });
    label(ctx, {
      name: 'Pack Num',
      x: GUTTER + cardW + 26,
      y: 498,
      w: 48,
      h: 28,
      text: '8',
      size: 22,
      weight: '700',
      color: C.red,
    });
    label(ctx, {
      name: 'Pack Unit',
      x: GUTTER + cardW + 70,
      y: 506,
      w: 60,
      h: 20,
      text: '次剩余',
      size: 12,
      color: C.muted,
    });
    label(ctx, {
      name: 'Pack S',
      x: GUTTER + cardW + 26,
      y: 528,
      w: cardW - 28,
      h: 18,
      text: '点按查看权益',
      size: 12,
      color: C.muted,
    });

    classroomDock(ctx, 0);
  });
}

function buildLearn(ctx, originX) {
  board(ctx, '教室 Learn', originX, 0, W, H, fills(C.bg), () => {
    rect(ctx, {
      name: 'Wash',
      x: 0,
      y: 0,
      w: W,
      h: 110,
      fills: fills(C.washTop),
    });
    statusChrome(ctx, '教室');

    // featured teacher card
    rect(ctx, {
      name: 'Teacher Card',
      x: GUTTER,
      y: 110,
      w: W - GUTTER * 2,
      h: 168,
      r: R_LG,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    rect(ctx, {
      name: 'Avatar',
      x: GUTTER + 16,
      y: 126,
      w: 88,
      h: 112,
      r: 12,
      fills: fills(C.blueSoft),
    });
    rect(ctx, {
      name: 'Flag',
      x: GUTTER + 16,
      y: 214,
      w: 48,
      h: 22,
      r: 6,
      fills: fills(C.warnSoft),
    });
    label(ctx, {
      name: 'Flag L',
      x: GUTTER + 16,
      y: 216,
      w: 48,
      h: 18,
      text: '在场',
      size: 11,
      weight: '700',
      color: C.warn,
    });
    label(ctx, {
      name: 'Teacher Name',
      x: GUTTER + 120,
      y: 130,
      w: 180,
      h: 26,
      text: '王老师',
      size: 18,
      weight: '700',
    });
    rect(ctx, {
      name: 'Tag Teach',
      x: GUTTER + 120,
      y: 164,
      w: 56,
      h: 22,
      r: 6,
      fills: fills(C.blueSoft),
    });
    label(ctx, {
      name: 'Tag Teach L',
      x: GUTTER + 120,
      y: 166,
      w: 56,
      h: 18,
      text: '授课中',
      size: 11,
      weight: '600',
      color: C.blueDeep,
    });
    rect(ctx, {
      name: 'Tag People',
      x: GUTTER + 184,
      y: 164,
      w: 64,
      h: 22,
      r: 6,
      fills: fills(C.surfaceHigh),
    });
    label(ctx, {
      name: 'Tag People L',
      x: GUTTER + 184,
      y: 166,
      w: 64,
      h: 18,
      text: '在场 3',
      size: 11,
      color: C.muted,
    });
    rect(ctx, {
      name: 'Schedule Mini',
      x: GUTTER + 120,
      y: 210,
      w: 88,
      h: 30,
      r: R_PILL,
      fills: fills(C.blueDeep),
    });
    label(ctx, {
      name: 'Schedule Mini L',
      x: GUTTER + 120,
      y: 216,
      w: 88,
      h: 20,
      text: '本周排班',
      size: 12,
      weight: '600',
      color: '#ffffff',
    });

    // facilities
    label(ctx, {
      name: 'Fac1',
      x: GUTTER,
      y: 296,
      w: 120,
      h: 18,
      text: '● 门禁 正常',
      size: 12,
      color: C.ok,
    });
    label(ctx, {
      name: 'Fac2',
      x: 140,
      y: 296,
      w: 120,
      h: 18,
      text: '● 空调 开',
      size: 12,
      color: C.ok,
    });

    // booking deal card
    rect(ctx, {
      name: 'Deal Card',
      x: GUTTER,
      y: 330,
      w: W - GUTTER * 2,
      h: 140,
      r: R_CARD,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Deal Eyebrow',
      x: GUTTER + 16,
      y: 346,
      w: 100,
      h: 18,
      text: '本场预约',
      size: 12,
      color: C.muted,
    });
    rect(ctx, {
      name: 'Badge',
      x: W - GUTTER - 80,
      y: 344,
      w: 64,
      h: 24,
      r: R_PILL,
      fills: fills(C.warnSoft),
    });
    label(ctx, {
      name: 'Badge L',
      x: W - GUTTER - 80,
      y: 347,
      w: 64,
      h: 18,
      text: '待签到',
      size: 11,
      weight: '700',
      color: C.warn,
    });
    label(ctx, {
      name: 'Deal Time',
      x: GUTTER + 16,
      y: 372,
      w: 240,
      h: 26,
      text: '今天 14:00–16:00',
      size: 17,
      weight: '700',
    });
    label(ctx, {
      name: 'Deal Meta',
      x: GUTTER + 16,
      y: 406,
      w: 240,
      h: 18,
      text: '消操实操 · 王老师',
      size: 13,
      color: C.muted,
    });
    rect(ctx, {
      name: 'Checkin',
      x: GUTTER + 16,
      y: 432,
      w: 88,
      h: 28,
      r: R_PILL,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Checkin L',
      x: GUTTER + 16,
      y: 437,
      w: 88,
      h: 18,
      text: '到店签到',
      size: 12,
      weight: '600',
      color: '#ffffff',
    });

    // handouts entry
    rect(ctx, {
      name: 'Handout Entry',
      x: GUTTER,
      y: 490,
      w: W - GUTTER * 2,
      h: 64,
      r: R_CARD,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Handout Title',
      x: GUTTER + 16,
      y: 512,
      w: 200,
      h: 24,
      text: '课件资料',
      size: 16,
      weight: '600',
    });
    label(ctx, {
      name: 'Handout Chev',
      x: W - GUTTER - 36,
      y: 512,
      w: 24,
      h: 24,
      text: '›',
      size: 20,
      color: C.hint,
    });

    classroomDock(ctx, 1);
  });
}

function buildMe(ctx, originX) {
  board(ctx, '我的 Me', originX, 0, W, H, fills(C.bg), () => {
    rect(ctx, {
      name: 'Wash',
      x: 0,
      y: 0,
      w: W,
      h: 180,
      fills: fills(C.washTop),
    });
    statusChrome(ctx);
    label(ctx, {
      name: 'Brand',
      x: GUTTER,
      y: 58,
      w: 120,
      h: 28,
      text: '我的',
      size: 22,
      weight: '700',
    });
    label(ctx, {
      name: 'Name',
      x: GUTTER,
      y: 100,
      w: 200,
      h: 28,
      text: '微信用户',
      size: 20,
      weight: '700',
    });
    label(ctx, {
      name: 'Invite',
      x: GUTTER,
      y: 132,
      w: 160,
      h: 18,
      text: '邀请码 AB12CD',
      size: 13,
      color: C.muted,
    });
    label(ctx, {
      name: 'Sub',
      x: GUTTER,
      y: 154,
      w: 180,
      h: 18,
      text: '学习指挥台',
      size: 13,
      color: C.muted,
    });
    label(ctx, {
      name: 'Settings',
      x: W - 48,
      y: 100,
      w: 32,
      h: 28,
      text: '⚙',
      size: 18,
      color: C.ink,
    });

    // account box
    rect(ctx, {
      name: 'Account Box',
      x: GUTTER,
      y: 196,
      w: W - GUTTER * 2,
      h: 140,
      r: R_LG,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Account Top',
      x: GUTTER + 16,
      y: 212,
      w: 160,
      h: 20,
      text: '考得怎么样',
      size: 13,
      color: C.muted,
    });
    [
      ['86%', '通过率'],
      ['120', '本周分钟'],
      ['7', '待复习'],
    ].forEach(([n, l], index) => {
      const x = GUTTER + 16 + index * 112;
      label(ctx, {
        name: `AccN ${l}`,
        x,
        y: 246,
        w: 96,
        h: 28,
        text: n,
        size: 22,
        weight: '700',
        color: index === 0 ? C.blueDeep : C.ink,
      });
      label(ctx, {
        name: `AccL ${l}`,
        x,
        y: 280,
        w: 96,
        h: 18,
        text: l,
        size: 12,
        color: C.muted,
      });
    });

    // today task
    rect(ctx, {
      name: 'Today Row',
      x: GUTTER,
      y: 356,
      w: W - GUTTER * 2,
      h: 88,
      r: R_CARD,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Today Lab',
      x: GUTTER + 16,
      y: 370,
      w: 48,
      h: 18,
      text: '今日',
      size: 12,
      color: C.muted,
    });
    label(ctx, {
      name: 'Today Val',
      x: GUTTER + 16,
      y: 394,
      w: 200,
      h: 24,
      text: '完成 1 套消操模考',
      size: 15,
      weight: '600',
    });
    label(ctx, {
      name: 'Continue',
      x: W - GUTTER - 100,
      y: 386,
      w: 84,
      h: 24,
      text: '刷题 ›',
      size: 14,
      weight: '600',
      color: C.blue,
    });

    // control grid
    rect(ctx, {
      name: 'Control Box',
      x: GUTTER,
      y: 464,
      w: W - GUTTER * 2,
      h: 168,
      r: R_LG,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Control Title',
      x: GUTTER + 16,
      y: 480,
      w: 120,
      h: 22,
      text: '常用功能',
      size: 15,
      weight: '700',
    });
    ['错题本', '学习周报', '继续刷题', '设置'].forEach((name, index) => {
      const x = GUTTER + 28 + index * 84;
      rect(ctx, {
        name: `Ctrl ${name}`,
        x: x + 10,
        y: 520,
        w: 40,
        h: 40,
        r: 12,
        fills: fills(C.blueSoft),
      });
      label(ctx, {
        name: `CtrlG ${name}`,
        x: x + 10,
        y: 528,
        w: 40,
        h: 24,
        text: name[0],
        size: 14,
        weight: '700',
        color: C.blueDeep,
      });
      label(ctx, {
        name: `CtrlL ${name}`,
        x,
        y: 570,
        w: 60,
        h: 18,
        text: name,
        size: 11,
        color: C.mutedStrong,
      });
    });

    // CTA dock above tab
    rect(ctx, {
      name: 'CTA',
      x: GUTTER,
      y: H - 160,
      w: W - GUTTER * 2,
      h: 48,
      r: 14,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'CTA L',
      x: GUTTER,
      y: H - 146,
      w: W - GUTTER * 2,
      h: 24,
      text: '去做今日模考',
      size: 16,
      weight: '600',
      color: '#ffffff',
    });

    classroomDock(ctx, 2);
  });
}

function buildBooking(ctx, originX) {
  board(ctx, '约课 Booking', originX, 0, W, H, fills(C.bg), () => {
    glassBack(ctx, '约课');

    const sessions = [
      ['消操实操 · 周六上午', '周六 09:00–11:00', '面授', '王老师', '余 6', false],
      ['理论冲刺 · 周日晚', '周日 19:00–21:00', '面授', '李老师', '余 2', false],
      ['应急演练专场', '下周三 14:00–16:00', '面授', '张老师', '已满', true],
    ];
    sessions.forEach((row, index) => {
      const [title, time, mode, teacher, rem, full] = row;
      const y = 110 + index * 120;
      rect(ctx, {
        name: `Session ${index}`,
        x: GUTTER,
        y,
        w: W - GUTTER * 2,
        h: 108,
        r: R_CARD,
        fills: fills(C.surface),
        shadow: softShadow(),
      });
      label(ctx, {
        name: `ST ${index}`,
        x: GUTTER + 16,
        y: y + 16,
        w: 240,
        h: 24,
        text: title,
        size: 16,
        weight: '600',
      });
      label(ctx, {
        name: `SM ${index}`,
        x: GUTTER + 16,
        y: y + 46,
        w: 220,
        h: 18,
        text: time,
        size: 13,
        color: C.muted,
      });
      rect(ctx, {
        name: `SC1 ${index}`,
        x: GUTTER + 16,
        y: y + 72,
        w: 44,
        h: 22,
        r: 6,
        fills: fills(C.blueSoft),
      });
      label(ctx, {
        name: `SC1L ${index}`,
        x: GUTTER + 16,
        y: y + 74,
        w: 44,
        h: 18,
        text: mode,
        size: 11,
        weight: '600',
        color: C.blueDeep,
      });
      rect(ctx, {
        name: `SC2 ${index}`,
        x: GUTTER + 68,
        y: y + 72,
        w: 56,
        h: 22,
        r: 6,
        fills: fills(C.surfaceHigh),
      });
      label(ctx, {
        name: `SC2L ${index}`,
        x: GUTTER + 68,
        y: y + 74,
        w: 56,
        h: 18,
        text: teacher,
        size: 11,
        color: C.muted,
      });
      label(ctx, {
        name: `SR ${index}`,
        x: W - GUTTER - 72,
        y: y + 40,
        w: 56,
        h: 22,
        text: rem,
        size: 14,
        weight: '600',
        color: full ? C.hint : C.blueDeep,
      });
    });
  });
}

function buildSessionDetail(ctx, originX) {
  board(ctx, '课次详情 Session', originX, 0, W, H, fills(C.bg), () => {
    glassBack(ctx, '课次详情');

    rect(ctx, {
      name: 'Hero Card',
      x: GUTTER,
      y: 110,
      w: W - GUTTER * 2,
      h: 200,
      r: R_LG,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Title',
      x: GUTTER + 16,
      y: 128,
      w: W - GUTTER * 2 - 32,
      h: 32,
      text: '消操实操 · 周六上午',
      size: 20,
      weight: '700',
    });
    label(ctx, {
      name: 'Time',
      x: GUTTER + 16,
      y: 170,
      w: 260,
      h: 22,
      text: '周六 09:00–11:00',
      size: 15,
      color: C.mutedStrong,
    });
    label(ctx, {
      name: 'Store',
      x: GUTTER + 16,
      y: 198,
      w: 260,
      h: 20,
      text: '南城店 · 面授',
      size: 14,
      color: C.muted,
    });
    label(ctx, {
      name: 'Teacher',
      x: GUTTER + 16,
      y: 228,
      w: 200,
      h: 22,
      text: '授课 王老师',
      size: 14,
      weight: '600',
    });
    label(ctx, {
      name: 'Remain',
      x: GUTTER + 16,
      y: 262,
      w: 120,
      h: 24,
      text: '剩余 6 席',
      size: 15,
      weight: '700',
      color: C.blueDeep,
    });

    rect(ctx, {
      name: 'Notes',
      x: GUTTER,
      y: 330,
      w: W - GUTTER * 2,
      h: 120,
      r: R_CARD,
      fills: fills(C.surface),
    });
    label(ctx, {
      name: 'Notes Title',
      x: GUTTER + 16,
      y: 346,
      w: 120,
      h: 22,
      text: '上课须知',
      size: 15,
      weight: '600',
    });
    label(ctx, {
      name: 'Notes Body',
      x: GUTTER + 16,
      y: 378,
      w: W - GUTTER * 2 - 32,
      h: 52,
      text: '请提前 10 分钟到店；刷脸开门；\n消耗 1 次套餐权益。',
      size: 13,
      color: C.muted,
    });

    rect(ctx, {
      name: 'Bottom Bar',
      x: 0,
      y: H - 96,
      w: W,
      h: 96,
      fills: fills(C.surface),
      strokes: strokeLine(),
    });
    label(ctx, {
      name: 'Price Hint',
      x: GUTTER,
      y: H - 64,
      w: 140,
      h: 24,
      text: '扣减 1 次',
      size: 14,
      color: C.muted,
    });
    rect(ctx, {
      name: 'Enroll',
      x: W - GUTTER - 160,
      y: H - 72,
      w: 160,
      h: 48,
      r: 14,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Enroll L',
      x: W - GUTTER - 160,
      y: H - 58,
      w: 160,
      h: 24,
      text: '报名',
      size: 16,
      weight: '600',
      color: '#ffffff',
    });
  });
}

function buildTeacherDetail(ctx, originX) {
  board(ctx, '教师主页 Teacher', originX, 0, W, H, fills(C.bg), () => {
    glassBack(ctx, '老师');

    rect(ctx, {
      name: 'Profile',
      x: GUTTER,
      y: 110,
      w: W - GUTTER * 2,
      h: 280,
      r: R_LG,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    rect(ctx, {
      name: 'Avatar',
      x: (W - 96) / 2,
      y: 130,
      w: 96,
      h: 96,
      r: 48,
      fills: fills(C.blueSoft),
    });
    label(ctx, {
      name: 'Name',
      x: GUTTER,
      y: 244,
      w: W - GUTTER * 2,
      h: 28,
      text: '王老师',
      size: 20,
      weight: '700',
    });
    label(ctx, {
      name: 'Meta',
      x: GUTTER,
      y: 280,
      w: W - GUTTER * 2,
      h: 20,
      text: '高级 · 消操实操',
      size: 14,
      color: C.muted,
    });
    label(ctx, {
      name: 'Subjects',
      x: GUTTER + 16,
      y: 310,
      w: W - GUTTER * 2 - 32,
      h: 40,
      text: '擅长：消火栓操作、应急疏散演练、\n理论冲刺答疑',
      size: 13,
      color: C.mutedStrong,
    });

    rect(ctx, {
      name: 'Chat CTA',
      x: GUTTER,
      y: 420,
      w: W - GUTTER * 2,
      h: 48,
      r: 14,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Chat CTA L',
      x: GUTTER,
      y: 434,
      w: W - GUTTER * 2,
      h: 24,
      text: '聊天',
      size: 16,
      weight: '600',
      color: '#ffffff',
    });
  });
}

function buildLogin(ctx, originX) {
  board(ctx, '登录 Login', originX, 0, W, H, fills(C.bg), () => {
    rect(ctx, {
      name: 'Atm Wash',
      x: 0,
      y: 0,
      w: W,
      h: H,
      fills: fills(C.washTop),
    });
    rect(ctx, {
      name: 'Atm Fade',
      x: 0,
      y: H * 0.35,
      w: W,
      h: H * 0.65,
      fills: fills(C.bg),
    });

    // blurred home peek
    const doorSize = 120;
    rect(ctx, {
      name: 'Peek Door',
      x: (W - doorSize) / 2,
      y: 140,
      w: doorSize,
      h: doorSize,
      r: doorSize / 2,
      fills: fills(C.surface, 0),
      strokes: strokeLine({ color: C.blue, width: 3 }),
      opacity: 0.5,
    });

    rect(ctx, {
      name: 'Login Drawer',
      x: 0,
      y: H - 320,
      w: W,
      h: 320,
      r1: 24,
      r2: 24,
      r3: 0,
      r4: 0,
      fills: fills(C.surface),
      shadow: glassShadow(),
    });
    rect(ctx, {
      name: 'Handle',
      x: W / 2 - 20,
      y: H - 308,
      w: 40,
      h: 4,
      r: 2,
      fills: fills(C.line),
    });

    rect(ctx, {
      name: 'Logo Ring',
      x: GUTTER,
      y: H - 280,
      w: 40,
      h: 40,
      r: 20,
      fills: fills(C.blueSoft),
    });
    label(ctx, {
      name: 'Logo',
      x: GUTTER,
      y: H - 272,
      w: 40,
      h: 24,
      text: '消',
      size: 16,
      weight: '700',
      color: C.blueDeep,
    });
    label(ctx, {
      name: 'Brand',
      x: GUTTER + 52,
      y: H - 272,
      w: 160,
      h: 28,
      text: '消防教室',
      size: 18,
      weight: '700',
    });
    label(ctx, {
      name: 'Cancel',
      x: W - 72,
      y: H - 268,
      w: 56,
      h: 24,
      text: '取消',
      size: 14,
      color: C.muted,
    });

    rect(ctx, {
      name: 'Login CTA',
      x: GUTTER,
      y: H - 200,
      w: W - GUTTER * 2,
      h: 52,
      r: 14,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Login CTA L',
      x: GUTTER,
      y: H - 186,
      w: W - GUTTER * 2,
      h: 24,
      text: '微信一键登录',
      size: 17,
      weight: '600',
      color: '#ffffff',
    });

    label(ctx, {
      name: 'Agree',
      x: GUTTER,
      y: H - 130,
      w: W - GUTTER * 2,
      h: 40,
      text: '登录即表示同意 隐私政策 与 用户协议',
      size: 12,
      color: C.muted,
    });
  });
}

function buildTeachers(ctx, originX) {
  board(ctx, '本周排班 Teachers', originX, 0, W, H, fills(C.bg), () => {
    glassBack(ctx, '本周排班');

    // weekday chips
    ['一', '二', '三', '四', '五', '六', '日'].forEach((d, index) => {
      const x = GUTTER + index * 50;
      const on = index === 5;
      rect(ctx, {
        name: `Day ${d}`,
        x,
        y: 110,
        w: 42,
        h: 42,
        r: 21,
        fills: fills(on ? C.blue : C.surface),
        strokes: on ? undefined : strokeLine(),
      });
      label(ctx, {
        name: `DayL ${d}`,
        x,
        y: 120,
        w: 42,
        h: 22,
        text: d,
        size: 14,
        weight: on ? '700' : '400',
        color: on ? '#ffffff' : C.muted,
      });
    });

    label(ctx, {
      name: 'Date',
      x: GUTTER,
      y: 168,
      w: 200,
      h: 22,
      text: '周六 · 3 月 14 日',
      size: 15,
      weight: '600',
    });

    const slots = [
      ['09:00–11:00', '王老师 · 消操实操', '可咨询'],
      ['14:00–16:00', '李老师 · 理论冲刺', '可咨询'],
      ['19:00–21:00', '门店客服值班', '到店咨询'],
    ];
    slots.forEach(([time, who, action], index) => {
      const y = 206 + index * 100;
      rect(ctx, {
        name: `Slot ${index}`,
        x: GUTTER,
        y,
        w: W - GUTTER * 2,
        h: 88,
        r: R_CARD,
        fills: fills(C.surface),
        shadow: softShadow(),
      });
      label(ctx, {
        name: `SlotT ${index}`,
        x: GUTTER + 16,
        y: y + 18,
        w: 180,
        h: 22,
        text: time,
        size: 16,
        weight: '700',
      });
      label(ctx, {
        name: `SlotW ${index}`,
        x: GUTTER + 16,
        y: y + 48,
        w: 220,
        h: 20,
        text: who,
        size: 13,
        color: C.muted,
      });
      rect(ctx, {
        name: `SlotA ${index}`,
        x: W - GUTTER - 88,
        y: y + 28,
        w: 72,
        h: 32,
        r: R_PILL,
        fills: fills(C.blueSoft),
      });
      label(ctx, {
        name: `SlotAL ${index}`,
        x: W - GUTTER - 88,
        y: y + 34,
        w: 72,
        h: 20,
        text: action,
        size: 11,
        weight: '600',
        color: C.blueDeep,
      });
    });
  });
}

function buildChat(ctx, originX) {
  board(ctx, '聊天 Chat', originX, 0, W, H, fills(C.bg), () => {
    glassBack(ctx, '王老师');

    // bubbles
    rect(ctx, {
      name: 'Bubble In',
      x: GUTTER,
      y: 120,
      w: 240,
      h: 64,
      r: 16,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Bubble In L',
      x: GUTTER + 14,
      y: 138,
      w: 212,
      h: 36,
      text: '周六上午还有席位，\n需要我帮你留吗？',
      size: 14,
    });

    rect(ctx, {
      name: 'Bubble Out',
      x: W - GUTTER - 200,
      y: 204,
      w: 200,
      h: 48,
      r: 16,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Bubble Out L',
      x: W - GUTTER - 186,
      y: 216,
      w: 172,
      h: 24,
      text: '好的，我报名了',
      size: 14,
      color: '#ffffff',
    });

    rect(ctx, {
      name: 'Bubble In2',
      x: GUTTER,
      y: 272,
      w: 220,
      h: 48,
      r: 16,
      fills: fills(C.surface),
      shadow: softShadow(),
    });
    label(ctx, {
      name: 'Bubble In2 L',
      x: GUTTER + 14,
      y: 286,
      w: 192,
      h: 24,
      text: '到店刷脸即可进门',
      size: 14,
    });

    // composer
    rect(ctx, {
      name: 'Composer',
      x: 0,
      y: H - 84,
      w: W,
      h: 84,
      fills: fills(C.surface),
      strokes: strokeLine(),
    });
    rect(ctx, {
      name: 'Input',
      x: GUTTER,
      y: H - 64,
      w: W - GUTTER * 2 - 72,
      h: 44,
      r: R_PILL,
      fills: fills(C.surfaceHigh),
    });
    label(ctx, {
      name: 'Input PH',
      x: GUTTER + 16,
      y: H - 52,
      w: 160,
      h: 22,
      text: '输入消息…',
      size: 14,
      color: C.hint,
    });
    rect(ctx, {
      name: 'Send',
      x: W - GUTTER - 56,
      y: H - 64,
      w: 56,
      h: 44,
      r: 22,
      fills: fills(C.blue),
    });
    label(ctx, {
      name: 'Send L',
      x: W - GUTTER - 56,
      y: H - 52,
      w: 56,
      h: 22,
      text: '↑',
      size: 16,
      weight: '700',
      color: '#ffffff',
    });
  });
}

function buildHandouts(ctx, originX) {
  board(ctx, '课件 Handouts', originX, 0, W, H, fills(C.bg), () => {
    glassBack(ctx, '课件');

    const items = [
      ['消火栓操作要点', 'PDF · 12 页', '更新 3 月'],
      ['疏散演练口令表', '图文', '更新 2 月'],
      ['理论冲刺错题精选', '题集 · 48 题', '更新 本周'],
    ];
    items.forEach(([title, meta, when], index) => {
      const y = 110 + index * 100;
      rect(ctx, {
        name: `HO ${index}`,
        x: GUTTER,
        y,
        w: W - GUTTER * 2,
        h: 88,
        r: R_CARD,
        fills: fills(C.surface),
        shadow: softShadow(),
      });
      rect(ctx, {
        name: `HOI ${index}`,
        x: GUTTER + 14,
        y: y + 18,
        w: 52,
        h: 52,
        r: 12,
        fills: fills(C.blueSoft),
      });
      label(ctx, {
        name: `HOT ${index}`,
        x: GUTTER + 80,
        y: y + 20,
        w: 220,
        h: 24,
        text: title,
        size: 15,
        weight: '600',
      });
      label(ctx, {
        name: `HOM ${index}`,
        x: GUTTER + 80,
        y: y + 50,
        w: 220,
        h: 18,
        text: `${meta} · ${when}`,
        size: 12,
        color: C.muted,
      });
      label(ctx, {
        name: `HOC ${index}`,
        x: W - GUTTER - 36,
        y: y + 32,
        w: 24,
        h: 24,
        text: '›',
        size: 20,
        color: C.hint,
      });
    });
  });
}

/**
 * @param {ReturnType<typeof penpot.createBuildContext>} ctx
 */
function addLibraryColors(ctx) {
  const entries = [
    ['c-bg', C.bg],
    ['c-wash-top', C.washTop],
    ['c-wash-mid', C.washMid],
    ['c-surface', C.surface],
    ['c-surface-high', C.surfaceHigh],
    ['c-blue', C.blue],
    ['c-blue-soft', C.blueSoft],
    ['c-blue-deep', C.blueDeep],
    ['c-red', C.red],
    ['c-red-soft', C.redSoft],
    ['c-ink', C.ink],
    ['c-muted', C.muted],
    ['c-hint', C.hint],
    ['c-line', C.line],
    ['c-danger', C.danger],
    ['c-ok', C.ok],
    ['c-warn', C.warn],
    ['glass-pill', C.glassPill],
  ];
  for (const [name, color] of entries) {
    ctx.addLibraryColor({
      name,
      color,
      opacity: 1,
      path: 'Tokens/Color',
    });
  }
}

async function main() {
  const ctx = penpot.createBuildContext({
    referer: 'lobn-fireclassroom/miniprogram_wechat',
  });

  ctx.addFile({ name: 'LOBN FireClassroom · 消防教室小程序' });
  addLibraryColors(ctx);

  buildFoundations(ctx);

  ctx.addPage({ name: '01 Tab 页' });
  buildHome(ctx, 0);
  buildLearn(ctx, 430);
  buildMe(ctx, 860);
  ctx.closePage();

  ctx.addPage({ name: '02 预约与老师' });
  buildBooking(ctx, 0);
  buildSessionDetail(ctx, 430);
  buildTeacherDetail(ctx, 860);
  buildLogin(ctx, 1290);
  ctx.closePage();

  ctx.addPage({ name: '03 教室扩展' });
  buildTeachers(ctx, 0);
  buildChat(ctx, 430);
  buildHandouts(ctx, 860);
  ctx.closePage();

  ctx.closeFile();

  await mkdir(ROOT, { recursive: true });
  const output = createWriteStream(OUT);
  const writable = Writable.toWeb(output);
  await penpot.exportStream(ctx, writable);
  console.log(`Wrote ${OUT}`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
