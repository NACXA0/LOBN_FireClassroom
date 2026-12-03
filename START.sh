#!/usr/bin/env bash
# 消防教室：启动 / 运维 / 环境；开发=生产同构（backend + frontend_admin/dist）
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
BACKEND_DIR="$ROOT/backend"
ADMIN_DIR="$ROOT/frontend_admin"
EXPORT_DIR="$ROOT/export"
PID_FILE="$BACKEND_DIR/data/classroom.pid"
VITE_PID_FILE="$BACKEND_DIR/data/admin-vite.pid"
LOG_FILE="$BACKEND_DIR/data/logs/classroom.log"
YES=0
CI=0

for arg in "$@"; do
  case "$arg" in
    --yes|-y) YES=1 ;;
    --ci) CI=1; YES=1 ;;
  esac
done

have() { command -v "$1" >/dev/null 2>&1; }

clear_screen() {
  if [[ -t 1 && "$CI" -eq 0 ]]; then
    printf '\033[H\033[2J'
  fi
}

pause_back() {
  if [[ "$CI" -eq 1 || "$YES" -eq 1 ]]; then return 0; fi
  echo
  read -r -p "按回车返回菜单… " _
}

need_uv() {
  have uv || {
    echo "未找到 uv，正在安装…"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="${HOME}/.local/bin:${PATH}"
  }
}

need_npm() {
  have npm || {
    echo "[FAIL] 需要 npm（管理前端 Vite）"
    return 1
  }
}

ensure_dirs() {
  mkdir -p "$BACKEND_DIR/data/"{face_staging,logs,backups}
}

run_uv() {
  (cd "$BACKEND_DIR" && uv "$@")
}

port_of() {
  if [[ -f "$BACKEND_DIR/config.yaml" ]]; then
    (cd "$BACKEND_DIR" && uv run python -c "from app.config import settings; print(settings.port)" 2>/dev/null) || echo 8900
  else
    echo 8900
  fi
}

# ---------- 环境 ----------
cmd_diagnose() {
  echo "=== 环境检测 ==="
  local fail=0
  need_uv
  have uv && echo "[OK] uv $(uv --version 2>/dev/null | head -1)" || { echo "[FAIL] uv"; fail=1; }
  have npm && echo "[OK] npm $(npm -v 2>/dev/null)" || echo "[WARN] 无 npm（开发/编译前端不可用）"
  local py
  py="$(uv python find 3.14 2>/dev/null || true)"
  if [[ -n "$py" ]]; then echo "[OK] python $py"; else echo "[WARN] 未安装 Python 3.14"; fi
  [[ -f "$BACKEND_DIR/pyproject.toml" ]] && echo "[OK] backend/pyproject.toml" || { echo "[FAIL] backend/pyproject.toml"; fail=1; }
  [[ -d "$BACKEND_DIR/app" ]] && echo "[OK] backend/app/" || { echo "[FAIL] backend/app/"; fail=1; }
  [[ -d "$ADMIN_DIR" ]] && echo "[OK] frontend_admin/" || echo "[WARN] 无 frontend_admin/"
  if [[ -d "$ROOT/miniprogram_wechat" ]]; then
    echo "[OK] miniprogram_wechat/"
    if [[ -f "$ROOT/miniprogram_wechat/config.js" ]]; then
      echo "[OK] miniprogram_wechat/config.js"
    elif [[ -f "$ROOT/miniprogram_wechat/config.example.js" ]]; then
      echo "[WARN] 无 config.js（将从 example 复制）"
    else
      echo "[WARN] 无小程序 config.example.js"
    fi
  else
    echo "[WARN] 无小程序目录"
  fi
  if [[ -f "$ADMIN_DIR/dist/index.html" ]]; then
    echo "[OK] frontend_admin/dist（生产可托管 /admin）"
  else
    echo "[WARN] 无 frontend_admin/dist（生产请编译或解压生产包）"
  fi
  if [[ -f "$BACKEND_DIR/config.yaml" ]]; then
    echo "[OK] backend/config.yaml"
    if (cd "$BACKEND_DIR" && uv run python -c "from app.config import settings; settings.validate_boot()" 2>/dev/null); then
      echo "[OK] 启动校验"
    else
      echo "[FAIL] 配置校验未通过"
      fail=1
    fi
  else
    echo "[WARN] 无 backend/config.yaml"
  fi
  [[ -d "$BACKEND_DIR/.venv" ]] && echo "[OK] backend/.venv" || echo "[WARN] 无 .venv"
  echo "--- 磁盘 ---"
  df -h "$ROOT" | tail -1
  return "$fail"
}

cmd_repair() {
  need_uv
  ensure_dirs
  echo "将执行: uv python install 3.14 && uv sync（在 backend/）"
  if [[ "$YES" -eq 1 ]] || { read -r -p "继续? [y/N] " a && [[ "$a" =~ ^[Yy]$ ]]; }; then
    (cd "$BACKEND_DIR" && uv python install 3.14 && uv sync)
  fi
  if [[ ! -f "$BACKEND_DIR/config.yaml" ]]; then
    cp "$BACKEND_DIR/config.example.yaml" "$BACKEND_DIR/config.yaml"
    echo "已生成 backend/config.yaml"
  fi
  if [[ ! -f "$ROOT/miniprogram_wechat/config.js" && -f "$ROOT/miniprogram_wechat/config.example.js" ]]; then
    cp "$ROOT/miniprogram_wechat/config.example.js" "$ROOT/miniprogram_wechat/config.js"
    echo "已生成 miniprogram_wechat/config.js（is_prod 与后端对齐）"
  fi
  if [[ -d "$ADMIN_DIR" ]] && have npm; then
    echo "安装管理前端依赖…"
    (cd "$ADMIN_DIR" && npm install) || true
  fi
  echo "修复完成"
}

cmd_test() {
  need_uv
  [[ -d "$BACKEND_DIR/.venv" ]] || { echo "先执行环境修复"; return 1; }
  echo "=== pytest ==="
  (cd "$BACKEND_DIR" && uv run pytest -q)
}

# ---------- 启动 ----------
is_running() {
  [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

vite_running() {
  [[ -f "$VITE_PID_FILE" ]] && kill -0 "$(cat "$VITE_PID_FILE")" 2>/dev/null
}

cmd_start() {
  need_uv
  ensure_dirs
  [[ -d "$BACKEND_DIR/.venv" ]] || cmd_repair
  [[ -f "$BACKEND_DIR/config.yaml" ]] || cp "$BACKEND_DIR/config.example.yaml" "$BACKEND_DIR/config.yaml"
  if is_running; then
    echo "已在运行 pid=$(cat "$PID_FILE")"
    return 0
  fi
  local port
  port="$(port_of)"
  (
    cd "$BACKEND_DIR"
    # 单 worker + max-requests：1.5G 内存机长时间运行可回收泄漏；日志靠 loguru 滚动，stdout 仅兜底
    nohup uv run uvicorn app.main:app \
      --host 0.0.0.0 \
      --port "$port" \
      --workers 1 \
      --limit-max-requests 5000 \
      --timeout-keep-alive 30 \
      >>"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
  )
  echo "已启动 pid=$(cat "$PID_FILE")  port=$port  log=$LOG_FILE"
  echo "API:    http://127.0.0.1:${port}/health"
  if [[ -f "$ADMIN_DIR/dist/index.html" ]]; then
    echo "管理:  http://127.0.0.1:${port}/admin/"
  else
    echo "管理:  未构建（开发请选「开发」；或编译 / 解压生产包 → frontend_admin/dist）"
  fi
}

cmd_start_fg() {
  need_uv
  ensure_dirs
  [[ -d "$BACKEND_DIR/.venv" ]] || cmd_repair
  [[ -f "$BACKEND_DIR/config.yaml" ]] || cp "$BACKEND_DIR/config.example.yaml" "$BACKEND_DIR/config.yaml"
  local port
  port="$(port_of)"
  echo "前台 API port=$port（Ctrl+C 停止）"
  (cd "$BACKEND_DIR" && uv run uvicorn app.main:app --host 0.0.0.0 --port "$port")
}

cmd_dev() {
  need_uv
  need_npm || return 1
  ensure_dirs
  [[ -d "$BACKEND_DIR/.venv" ]] || cmd_repair
  [[ -f "$BACKEND_DIR/config.yaml" ]] || cp "$BACKEND_DIR/config.example.yaml" "$BACKEND_DIR/config.yaml"
  [[ -d "$ADMIN_DIR/node_modules" ]] || (cd "$ADMIN_DIR" && npm install)

  local port
  port="$(port_of)"
  if is_running; then
    echo "先停止后台 API（与开发端口冲突）…"
    cmd_stop
  fi

  # 管理端 UI 与生产一致：仅微信扫码。联调可用 POST /api/admin/login（界面不展示）。
  if grep -qE '^[[:space:]]*is_prod:[[:space:]]*true' "$BACKEND_DIR/config.yaml" 2>/dev/null; then
    echo "[WARN] config.yaml 中 is_prod: true — 仅微信扫码登录"
  else
    echo "管理端登录：微信扫码（与生产一致）；联调可 API 登录示例账号"
  fi
  echo "开发模式：后端 :${port} + Vite :5173/admin/"
  echo "浏览器打开 http://127.0.0.1:5173/admin/ （API 代理到后端）"
  echo "小程序：微信开发者工具打开 miniprogram_wechat/"
  echo "Ctrl+C 同时停止两端"
  echo "----------------------------------------"

  (
    cd "$BACKEND_DIR"
    uv run uvicorn app.main:app --host 0.0.0.0 --port "$port" --reload &
    echo $! >"$PID_FILE"
  )
  local api_pid
  api_pid="$(cat "$PID_FILE")"

  cleanup() {
    echo
    echo "正在停止开发进程…"
    kill "$api_pid" 2>/dev/null || true
    wait "$api_pid" 2>/dev/null || true
    rm -f "$PID_FILE" "$VITE_PID_FILE"
  }
  trap cleanup EXIT INT TERM

  (cd "$ADMIN_DIR" && npm run dev)
}

cmd_build_admin() {
  need_npm || return 1
  [[ -d "$ADMIN_DIR" ]] || { echo "无 frontend_admin/"; return 1; }
  echo "编译管理前端 → frontend_admin/dist"
  (cd "$ADMIN_DIR" && npm install && npm run build)
  echo "完成: $ADMIN_DIR/dist"
}

cmd_export() {
  # 不含编译：要求已有 dist；单包解压即用，结构与开发一致
  ensure_dirs
  mkdir -p "$EXPORT_DIR"
  local stamp
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  local out="$EXPORT_DIR/LOBN_FireClassroom-${stamp}.zip"
  local stage
  stage="$(mktemp -d)"
  local pkg="$stage/LOBN_FireClassroom"

  echo "=== 导出生产包（解压即用）==="
  echo "结构：LOBN_FireClassroom/{START.sh,backend,frontend_admin/dist,deploy}"

  if [[ ! -f "$ADMIN_DIR/dist/index.html" ]]; then
    echo "[FAIL] 无 frontend_admin/dist，请先「编译前端」再导出（导出本身不编译）"
    rm -rf "$stage"
    return 1
  fi

  mkdir -p "$pkg/backend" "$pkg/frontend_admin" "$pkg/deploy"
  cp "$ROOT/START.sh" "$pkg/START.sh"
  chmod +x "$pkg/START.sh"
  [[ -f "$ROOT/README.md" ]] && cp "$ROOT/README.md" "$pkg/README.md"

  rsync -a \
    --exclude '.venv' \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    --exclude 'data' \
    --exclude '.pytest_cache' \
    --exclude 'tests' \
    --exclude '.ruff_cache' \
    --exclude 'START.sh' \
    "$BACKEND_DIR/app" "$BACKEND_DIR/pyproject.toml" \
    "$pkg/backend/"
  [[ -f "$BACKEND_DIR/uv.lock" ]] && cp "$BACKEND_DIR/uv.lock" "$pkg/backend/"
  [[ -f "$BACKEND_DIR/config.example.yaml" ]] && cp "$BACKEND_DIR/config.example.yaml" "$pkg/backend/"
  mkdir -p "$pkg/backend/data/"{face_staging,logs,backups}

  rsync -a "$ADMIN_DIR/dist" "$pkg/frontend_admin/"
  rsync -a --exclude '.git' "$ROOT/deploy/" "$pkg/deploy/" 2>/dev/null || true

  cat >"$pkg/README-RUN.txt" <<'EOF'
消防教室生产包（解压即用）

目录与开发同构：
  LOBN_FireClassroom/START.sh
  LOBN_FireClassroom/backend/
  LOBN_FireClassroom/frontend_admin/dist/
  LOBN_FireClassroom/deploy/

1. cd LOBN_FireClassroom
2. ./START.sh          → 环境检测 → 环境修复
3. 编辑 backend/config.yaml（可由 config.example.yaml 复制）
4. ./START.sh start    → API + /admin/

小程序请用微信开发者工具打开源码仓的 miniprogram_wechat/，不在本包内。
EOF

  if have zip; then
    (cd "$stage" && zip -qr "$out" LOBN_FireClassroom)
  else
    (cd "$stage" && tar -czf "${out%.zip}.tar.gz" LOBN_FireClassroom)
    out="${out%.zip}.tar.gz"
  fi
  ln -sfn "$(basename "$out")" "$EXPORT_DIR/LOBN_FireClassroom.zip"
  echo "[OK] $out"
  echo "软链: $EXPORT_DIR/LOBN_FireClassroom.zip"
  rm -rf "$stage"
}

cmd_stop() {
  if vite_running; then
    kill "$(cat "$VITE_PID_FILE")" 2>/dev/null || true
    rm -f "$VITE_PID_FILE"
  fi
  if ! is_running; then
    echo "未运行"
    rm -f "$PID_FILE"
    return 0
  fi
  kill "$(cat "$PID_FILE")" 2>/dev/null || true
  sleep 1
  if is_running; then kill -9 "$(cat "$PID_FILE")" 2>/dev/null || true; fi
  rm -f "$PID_FILE"
  echo "已停止"
}

# ---------- 运维 ----------
cmd_status() {
  echo "=== 状态 ==="
  if is_running; then
    echo "API: running  pid=$(cat "$PID_FILE")"
  else
    echo "API: stopped"
  fi
  echo "端口: $(port_of)"
  echo "数据: $BACKEND_DIR/data"
  [[ -f "$ADMIN_DIR/dist/index.html" ]] && echo "前端: frontend_admin/dist 就绪" || echo "前端: 未构建"
  echo "导出目录: $EXPORT_DIR"
  echo "--- 最近日志 ---"
  if [[ -f "$LOG_FILE" ]]; then tail -n 25 "$LOG_FILE"; else echo "(无日志)"; fi
}

cmd_logs() {
  mkdir -p "$(dirname "$LOG_FILE")"
  touch "$LOG_FILE"
  echo "跟踪日志（Ctrl+C 返回）: $LOG_FILE"
  trap 'trap - INT; echo; echo "已停止跟踪"' INT
  tail -f "$LOG_FILE" || true
  trap - INT
}

cmd_help() {
  cat <<EOF
用法: ./START.sh [子命令] [--yes|--ci]

消防教室：交易 / 授权发件箱 / 管理后台
目录约定（开发=生产）：
  LOBN_FireClassroom/START.sh
  LOBN_FireClassroom/backend/
  LOBN_FireClassroom/frontend_admin/dist/
  LOBN_FireClassroom/miniprogram_wechat/   # 微信开发者工具打开

启动菜单：
  后台启动 / 前台 API / 开发(Vite+后端) / 编译前端 / 导出生产包 / 杀死进程

开发菜单：
  数据架构检测 / 修复结构 / 注入示例 / 重建数据库

导出：不编译；打 LOBN_FireClassroom.zip（解压即用）。
子命令: diagnose | repair | start | start-fg | dev | build-admin | export | stop | status | logs | test
         db-check | db-fix | db-seed | db-rebuild | help
EOF
}

run_action() {
  local title="$1"
  shift
  clear_screen
  echo "消防教室 · $title"
  echo "----------------------------------------"
  "$@" || true
  pause_back
}

menu_start() {
  while true; do
    clear_screen
    cat <<EOF
消防教室 · 启动
  1) 后台启动（生产：API，有 dist 则托管 /admin）
  2) 前台启动 API
  3) 开发（Vite 管理端 + 后端，终端）
  4) 编译前端
  5) 导出生产包（解压即用）
  6) 杀死进程
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "后台启动" cmd_start ;;
      2) clear_screen; echo "消防教室 · 前台 API"; echo "----------------------------------------"; cmd_start_fg || true; pause_back ;;
      3) clear_screen; echo "消防教室 · 开发"; echo "----------------------------------------"; cmd_dev || true; pause_back ;;
      4) run_action "编译前端" cmd_build_admin ;;
      5) run_action "导出生产包" cmd_export ;;
      6) run_action "杀死进程" cmd_stop ;;
      0) return 0 ;;
      *) ;;
    esac
  done
}

admin_console_flag() {
  echo "$BACKEND_DIR/data/admin_console.enabled"
}

cmd_admin_console_status() {
  ensure_dirs
  local f
  f="$(admin_console_flag)"
  if [[ -f "$f" ]]; then
    local v
    v="$(tr -d '[:space:]' <"$f" | tr '[:upper:]' '[:lower:]')"
    case "$v" in
      0|false|off|no|disabled) echo "管理端开关: 关闭（$f）" ;;
      *) echo "管理端开关: 开启（$f）" ;;
    esac
  else
    echo "管理端开关: 未写覆盖文件（沿用 config.yaml admin_console_enabled）"
  fi
}

cmd_admin_console_set() {
  ensure_dirs
  local want="$1"
  local f
  f="$(admin_console_flag)"
  if [[ "$want" == "on" ]]; then
    printf '1\n' >"$f"
    echo "已开启管理端 → $f"
  else
    printf '0\n' >"$f"
    echo "已关闭管理端 → $f（前端不可进，/api/admin 接口不可用）"
  fi
}

menu_ops() {
  while true; do
    clear_screen
    cat <<EOF
消防教室 · 运维
  1) 状态
  2) 日志（跟踪）
  3) 帮助
  4) 管理端开关状态
  5) 开启管理端
  6) 关闭管理端（前后端接口均不可用）
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "状态" cmd_status ;;
      2) clear_screen; echo "消防教室 · 日志"; echo "----------------------------------------"; cmd_logs; pause_back ;;
      3) run_action "帮助" cmd_help ;;
      4) run_action "管理端开关状态" cmd_admin_console_status ;;
      5) run_action "开启管理端" cmd_admin_console_set on ;;
      6)
        if confirm_many "关闭管理端？关闭后不可登录且全部管理接口不可用" 2; then
          run_action "关闭管理端" cmd_admin_console_set off
        else
          echo "已取消"; pause_back
        fi
        ;;
      0) return 0 ;;
      *) ;;
    esac
  done
}

menu_env() {
  while true; do
    clear_screen
    cat <<EOF
消防教室 · 环境检测
  1) 环境检测
  2) 环境修复 / 安装
  3) 自动化测试
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "环境检测" cmd_diagnose ;;
      2) run_action "环境修复" cmd_repair ;;
      3) run_action "自动化测试" cmd_test ;;
      0) return 0 ;;
      *) ;;
    esac
  done
}

confirm_many() {
  # 多次确认危险操作；返回 0=同意
  local prompt="$1"
  local times="${2:-3}"
  local i a
  if [[ "$YES" -eq 1 ]]; then
    echo "[--yes] 跳过确认: $prompt"
    return 0
  fi
  for ((i = 1; i <= times; i++)); do
    read -r -p "确认 $i/$times — $prompt [y/N] " a
    [[ "$a" =~ ^[Yy]$ ]] || return 1
  done
  return 0
}

cmd_dev_check() {
  need_uv
  ensure_dirs
  (cd "$BACKEND_DIR" && uv run python -m scripts.dev_tools check)
}

cmd_dev_fix_schema() {
  need_uv
  ensure_dirs
  echo "=== 数据架构修复 ==="
  echo "将执行 create_all + 列迁移。默认尽量保留已有业务数据。"
  echo "若结构严重损坏，建议改用「重建数据库」（会清空全部数据）。"
  if ! confirm_many "确认修复数据结构（可能改表）？" 2; then
    echo "已取消"
    return 1
  fi
  (cd "$BACKEND_DIR" && uv run python -m scripts.dev_tools fix)
}

cmd_dev_seed() {
  need_uv
  ensure_dirs
  echo "=== 注入示例数据 ==="
  echo "将写入示例门店信息、商品、老师/排班、课程与测验（已有记录不重复插入）。"
  if [[ "$YES" -eq 1 ]] || { read -r -p "二次确认：注入示例数据? [y/N] " a && [[ "$a" =~ ^[Yy]$ ]]; }; then
    (cd "$BACKEND_DIR" && uv run python -m scripts.dev_tools seed)
  else
    echo "已取消"
  fi
}

cmd_dev_rebuild() {
  need_uv
  ensure_dirs
  echo "=== 重建数据库 ==="
  echo "将删除 backend/data/classroom.sqlite3（含 WAL），并重新建库 + 注入示例数据。"
  echo "全部业务数据将丢失，不可恢复。"
  if ! confirm_many "确认清空并重建数据库？" 3; then
    echo "已取消"
    return 1
  fi
  (cd "$BACKEND_DIR" && uv run python -m scripts.dev_tools rebuild)
}

cmd_dev_purge_demo() {
  need_uv
  ensure_dirs
  echo "=== 清除示例商品与活动 ==="
  echo "仅删除标记为示例（is_demo）的商品与活动，不影响真实业务数据。"
  if [[ "$YES" -eq 1 ]] || { read -r -p "二次确认：清除示例数据? [y/N] " a && [[ "$a" =~ ^[Yy]$ ]]; }; then
    (cd "$BACKEND_DIR" && uv run python scripts/purge_demo.py)
  else
    echo "已取消"
  fi
}

menu_dev() {
  while true; do
    clear_screen
    cat <<EOF
消防教室 · 开发
  1) 数据架构检测（连接 / 表结构 / 内容概况）
  2) 修复数据结构（保留数据；两次确认）
  3) 注入示例数据（二次确认）
  4) 重建数据库（清空全部；三次确认）
  5) 清除示例商品/活动（二次确认；不上管理端）
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "数据架构检测" cmd_dev_check ;;
      2) run_action "修复数据结构" cmd_dev_fix_schema ;;
      3) run_action "注入示例数据" cmd_dev_seed ;;
      4) run_action "重建数据库" cmd_dev_rebuild ;;
      5) run_action "清除示例数据" cmd_dev_purge_demo ;;
      0) return 0 ;;
      *) ;;
    esac
  done
}

menu() {
  while true; do
    clear_screen
    cat <<EOF
消防教室 · API + 管理后台 + 小程序
  1) 启动
  2) 运维
  3) 环境检测
  4) 开发
  0) 退出
EOF
    read -r -p "> " choice
    case "$choice" in
      1) menu_start ;;
      2) menu_ops ;;
      3) menu_env ;;
      4) menu_dev ;;
      0) clear_screen; exit 0 ;;
      *) ;;
    esac
  done
}

main() {
  local cmd="${1:-}"
  case "$cmd" in
    "") menu ;;
    diagnose) cmd_diagnose ;;
    repair|install) cmd_repair ;;
    start) cmd_start ;;
    start-fg) cmd_start_fg ;;
    dev) cmd_dev ;;
    build-admin|build) cmd_build_admin ;;
    export) cmd_export ;;
    stop|kill) cmd_stop ;;
    restart) cmd_stop; cmd_start ;;
    status) cmd_status ;;
    logs) cmd_logs ;;
    test) cmd_test ;;
    db-check|dev-check) cmd_dev_check ;;
    db-fix|dev-fix) cmd_dev_fix_schema ;;
    db-seed|dev-seed) cmd_dev_seed ;;
    db-rebuild|dev-rebuild) cmd_dev_rebuild ;;
    help|-h|--help) cmd_help ;;
    *) echo "未知: $cmd"; cmd_help; exit 1 ;;
  esac
}

main "$@"
