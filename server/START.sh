#!/usr/bin/env bash
# 消防教室云端：启动 / 运维 / 环境；开发= Vite 管理后台 + uvicorn；导出 runtime zip
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
REPO="$(cd "$ROOT/.." && pwd)"
ADMIN_DIR="$REPO/admin"
EXPORT_DIR="$REPO/export"
PID_FILE="$ROOT/data/classroom.pid"
VITE_PID_FILE="$ROOT/data/admin-vite.pid"
LOG_FILE="$ROOT/data/logs/classroom.log"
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
  mkdir -p "$ROOT/data/"{face_staging,logs,backups}
}

port_of() {
  if [[ -f "$ROOT/config.yaml" ]]; then
    uv run python -c "from app.config import settings; print(settings.port)" 2>/dev/null || echo 8900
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
  [[ -f "$ROOT/pyproject.toml" ]] && echo "[OK] pyproject.toml" || { echo "[FAIL] pyproject.toml"; fail=1; }
  [[ -d "$ROOT/app" ]] && echo "[OK] app/" || { echo "[FAIL] app/"; fail=1; }
  [[ -d "$ADMIN_DIR" ]] && echo "[OK] admin/" || echo "[WARN] 无 admin/"
  if [[ -f "$ADMIN_DIR/dist/index.html" ]]; then
    echo "[OK] admin/dist（生产可托管 /admin）"
  else
    echo "[WARN] 无 admin/dist（生产请编译或解压 frontend.zip）"
  fi
  if [[ -f "$ROOT/config.yaml" ]]; then
    echo "[OK] config.yaml"
    if uv run python -c "from app.config import settings; settings.validate_boot()" 2>/dev/null; then
      echo "[OK] 启动校验"
    else
      echo "[FAIL] 配置校验未通过"
      fail=1
    fi
  else
    echo "[WARN] 无 config.yaml"
  fi
  [[ -d "$ROOT/.venv" ]] && echo "[OK] .venv" || echo "[WARN] 无 .venv"
  echo "--- 磁盘 ---"
  df -h "$ROOT" | tail -1
  return "$fail"
}

cmd_repair() {
  need_uv
  ensure_dirs
  echo "将执行: uv python install 3.14 && uv sync"
  if [[ "$YES" -eq 1 ]] || { read -r -p "继续? [y/N] " a && [[ "$a" =~ ^[Yy]$ ]]; }; then
    uv python install 3.14
    uv sync
  fi
  if [[ ! -f "$ROOT/config.yaml" ]]; then
    cp "$ROOT/config.example.yaml" "$ROOT/config.yaml"
    echo "已生成 config.yaml"
  fi
  if [[ -d "$ADMIN_DIR" ]] && have npm; then
    echo "安装管理前端依赖…"
    (cd "$ADMIN_DIR" && npm install) || true
  fi
  echo "修复完成"
}

cmd_test() {
  need_uv
  [[ -d "$ROOT/.venv" ]] || { echo "先执行环境修复"; return 1; }
  echo "=== pytest ==="
  uv run pytest -q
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
  [[ -d "$ROOT/.venv" ]] || cmd_repair
  [[ -f "$ROOT/config.yaml" ]] || cp "$ROOT/config.example.yaml" "$ROOT/config.yaml"
  if is_running; then
    echo "已在运行 pid=$(cat "$PID_FILE")"
    return 0
  fi
  local port
  port="$(port_of)"
  nohup uv run uvicorn app.main:app --host 0.0.0.0 --port "$port" >>"$LOG_FILE" 2>&1 &
  echo $! >"$PID_FILE"
  echo "已启动 pid=$(cat "$PID_FILE")  port=$port  log=$LOG_FILE"
  echo "API:    http://127.0.0.1:${port}/health"
  if [[ -f "$ADMIN_DIR/dist/index.html" ]]; then
    echo "管理:  http://127.0.0.1:${port}/admin/"
  else
    echo "管理:  未构建（开发请选「开发」；或编译/解压 frontend.zip → admin/dist）"
  fi
}

cmd_start_fg() {
  need_uv
  ensure_dirs
  [[ -d "$ROOT/.venv" ]] || cmd_repair
  [[ -f "$ROOT/config.yaml" ]] || cp "$ROOT/config.example.yaml" "$ROOT/config.yaml"
  local port
  port="$(port_of)"
  echo "前台 API port=$port（Ctrl+C 停止）"
  uv run uvicorn app.main:app --host 0.0.0.0 --port "$port"
}

cmd_dev() {
  need_uv
  need_npm || return 1
  ensure_dirs
  [[ -d "$ROOT/.venv" ]] || cmd_repair
  [[ -f "$ROOT/config.yaml" ]] || cp "$ROOT/config.example.yaml" "$ROOT/config.yaml"
  [[ -d "$ADMIN_DIR/node_modules" ]] || (cd "$ADMIN_DIR" && npm install)

  local port
  port="$(port_of)"
  if is_running; then
    echo "先停止后台 API（与开发端口冲突）…"
    cmd_stop
  fi

  echo "开发模式：后端 :${port} + Vite :5173/admin/"
  echo "浏览器打开 http://127.0.0.1:5173/admin/ （API 代理到后端）"
  echo "Ctrl+C 同时停止两端"
  echo "----------------------------------------"

  uv run uvicorn app.main:app --host 0.0.0.0 --port "$port" --reload &
  local api_pid=$!
  echo "$api_pid" >"$PID_FILE"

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
  [[ -d "$ADMIN_DIR" ]] || { echo "无 admin/"; return 1; }
  echo "编译管理前端 → admin/dist"
  (cd "$ADMIN_DIR" && npm install && npm run build)
  echo "完成: $ADMIN_DIR/dist"
}

cmd_export() {
  # 不含编译：要求已有 dist；结构与开发一致
  ensure_dirs
  mkdir -p "$EXPORT_DIR"
  local stamp
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  local out_be="$EXPORT_DIR/backend-${stamp}.zip"
  local out_fe="$EXPORT_DIR/frontend-${stamp}.zip"
  local stage
  stage="$(mktemp -d)"

  echo "=== 导出部署包（仅运行所需）==="
  echo "结构对齐开发：server/ + admin/dist/"

  mkdir -p "$stage/server"
  rsync -a \
    --exclude '.venv' \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    --exclude 'data' \
    --exclude '.pytest_cache' \
    --exclude 'tests' \
    --exclude '.ruff_cache' \
    "$ROOT/app" "$ROOT/pyproject.toml" "$ROOT/START.sh" \
    "$stage/server/"
  [[ -f "$ROOT/uv.lock" ]] && cp "$ROOT/uv.lock" "$stage/server/"
  [[ -f "$ROOT/config.example.yaml" ]] && cp "$ROOT/config.example.yaml" "$stage/server/"
  mkdir -p "$stage/server/data/"{face_staging,logs,backups}
  cat >"$stage/server/README-RUN.txt" <<'EOF'
消防教室云端 backend（运行包）
1. cd server && uv sync
2. cp config.example.yaml config.yaml 并填写
3. ./START.sh start
管理前端解压 frontend.zip 使仓库出现 admin/dist/（与本 server 同级），
则 http://主机:端口/admin/ 可用。开发结构：
  LOBN_FireClassroom/server/
  LOBN_FireClassroom/admin/dist/
EOF

  if have zip; then
    (cd "$stage" && zip -qr "$out_be" server)
  else
    (cd "$stage" && tar -czf "${out_be%.zip}.tar.gz" server)
    out_be="${out_be%.zip}.tar.gz"
  fi
  echo "[OK] $out_be"

  if [[ ! -f "$ADMIN_DIR/dist/index.html" ]]; then
    echo "[FAIL] 无 admin/dist，请先「编译前端」再导出（导出本身不编译）"
    rm -rf "$stage"
    return 1
  fi
  mkdir -p "$stage/admin"
  rsync -a "$ADMIN_DIR/dist" "$stage/admin/"
  cat >"$stage/admin/README-RUN.txt" <<'EOF'
解压后应得到：
  admin/dist/index.html
  admin/dist/assets/...
放到与 server/ 同级的 admin/ 下即可被 ./START.sh start 托管。
EOF
  if have zip; then
    (cd "$stage" && zip -qr "$out_fe" admin)
  else
    (cd "$stage" && tar -czf "${out_fe%.zip}.tar.gz" admin)
    out_fe="${out_fe%.zip}.tar.gz"
  fi
  echo "[OK] $out_fe"

  # 稳定文件名软链，方便脚本取用
  ln -sfn "$(basename "$out_be")" "$EXPORT_DIR/backend.zip"
  ln -sfn "$(basename "$out_fe")" "$EXPORT_DIR/frontend.zip"
  echo "软链: $EXPORT_DIR/backend.zip  $EXPORT_DIR/frontend.zip"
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
  echo "数据: $ROOT/data"
  [[ -f "$ADMIN_DIR/dist/index.html" ]] && echo "前端: admin/dist 就绪" || echo "前端: 未构建"
  echo "导出目录: $EXPORT_DIR"
  echo "--- 最近日志 ---"
  if [[ -f "$LOG_FILE" ]]; then tail -n 25 "$LOG_FILE"; else echo "(尚日志)"; fi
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
  LOBN_FireClassroom/server/     本 API
  LOBN_FireClassroom/admin/dist  管理前端静态资源

启动菜单：
  后台启动 / 前台 API / 开发(Vite+后端) / 编译前端 / 导出 zip / 杀死进程

导出：不编译；打 backend.zip + frontend.zip（仅运行所需）。
子命令: diagnose | repair | start | start-fg | dev | build-admin | export | stop | status | logs | test | help
EOF
}

run_action() {
  local title="$1"
  shift
  clear_screen
  echo "消防教室云端 · $title"
  echo "----------------------------------------"
  "$@" || true
  pause_back
}

menu_start() {
  while true; do
    clear_screen
    cat <<EOF
消防教室云端 · 启动
  1) 后台启动（生产：API，有 dist 则托管 /admin）
  2) 前台启动 API
  3) 开发（Vite 管理端 + 后端，终端）
  4) 编译前端
  5) 导出部署包（backend.zip + frontend.zip，不编译）
  6) 杀死进程
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "后台启动" cmd_start ;;
      2) clear_screen; echo "消防教室云端 · 前台 API"; echo "----------------------------------------"; cmd_start_fg || true; pause_back ;;
      3) clear_screen; echo "消防教室云端 · 开发"; echo "----------------------------------------"; cmd_dev || true; pause_back ;;
      4) run_action "编译前端" cmd_build_admin ;;
      5) run_action "导出部署包" cmd_export ;;
      6) run_action "杀死进程" cmd_stop ;;
      0) return 0 ;;
      *) ;;
    esac
  done
}

menu_ops() {
  while true; do
    clear_screen
    cat <<EOF
消防教室云端 · 运维
  1) 状态
  2) 日志（跟踪）
  3) 帮助
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "状态" cmd_status ;;
      2) clear_screen; echo "消防教室云端 · 日志"; echo "----------------------------------------"; cmd_logs; pause_back ;;
      3) run_action "帮助" cmd_help ;;
      0) return 0 ;;
      *) ;;
    esac
  done
}

menu_env() {
  while true; do
    clear_screen
    cat <<EOF
消防教室云端 · 环境检测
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

menu() {
  while true; do
    clear_screen
    cat <<EOF
消防教室云端 API + 管理后台
  1) 启动
  2) 运维
  3) 环境检测
  0) 退出
EOF
    read -r -p "> " choice
    case "$choice" in
      1) menu_start ;;
      2) menu_ops ;;
      3) menu_env ;;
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
    help|-h|--help) cmd_help ;;
    *) echo "未知: $cmd"; cmd_help; exit 1 ;;
  esac
}

main "$@"
