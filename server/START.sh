#!/usr/bin/env bash
# 消防教室云端 API 交互菜单：启动 / 运维 / 环境检测（选中后清屏覆盖刷新）
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
PID_FILE="$ROOT/data/classroom.pid"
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

ensure_dirs() {
  mkdir -p "$ROOT/data/"{face_staging,logs}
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
  local py
  py="$(uv python find 3.14 2>/dev/null || true)"
  if [[ -n "$py" ]]; then echo "[OK] python $py"; else echo "[WARN] 未安装 Python 3.14"; fi
  [[ -f "$ROOT/pyproject.toml" ]] && echo "[OK] pyproject.toml" || { echo "[FAIL] pyproject.toml"; fail=1; }
  [[ -d "$ROOT/app" ]] && echo "[OK] app/" || { echo "[FAIL] app/"; fail=1; }
  if [[ -f "$ROOT/config.yaml" ]]; then
    echo "[OK] config.yaml"
    if uv run python -c "from app.config import settings; settings.validate_boot()" 2>/dev/null; then
      echo "[OK] 启动校验（生产禁止模拟支付）"
    else
      echo "[FAIL] 配置校验未通过（检查 app_env / simulate_payment）"
      fail=1
    fi
  else
    echo "[WARN] 无 config.yaml（repair 可从 example 生成）"
  fi
  if [[ -d "$ROOT/.venv" ]]; then echo "[OK] .venv"; else echo "[WARN] 无 .venv"; fi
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
  echo "修复完成"
}

cmd_test() {
  need_uv
  [[ -d "$ROOT/.venv" ]] || { echo "先执行环境修复"; return 1; }
  echo "=== pytest（预约/授权结算/HMAC/营销/人脸暂存）==="
  uv run pytest -q
}

# ---------- 启动 ----------
is_running() {
  [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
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
  echo "健康检查: http://127.0.0.1:${port}/health"
}

cmd_start_fg() {
  need_uv
  ensure_dirs
  [[ -d "$ROOT/.venv" ]] || cmd_repair
  [[ -f "$ROOT/config.yaml" ]] || cp "$ROOT/config.example.yaml" "$ROOT/config.yaml"
  local port
  port="$(port_of)"
  echo "前台启动 port=$port（Ctrl+C 停止）"
  uv run uvicorn app.main:app --host 0.0.0.0 --port "$port"
}

cmd_stop() {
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
  echo "数据目录: $ROOT/data"
  echo "说明: 本服务不管门禁；授权由 SmartCenter 拉取"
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

消防教室云端：交易 / 时长 / 营销 / 授权发件箱 / 人脸暂存
不持有 ESP32 开门地址；生产环境禁止 simulate_payment=true

交互菜单：
  启动   后台启动 / 前台启动 / 杀死进程
  运维   状态 / 日志 / 帮助
  环境   环境检测 / 环境修复 / 自动化测试

子命令: diagnose | repair | start | start-fg | stop | status | logs | test | help
小程序端请用微信开发者工具打开上级目录 LOBN_FireClassroom/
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
  1) 后台启动
  2) 前台启动（开发）
  3) 杀死进程
  0) 返回上级
EOF
    read -r -p "> " c
    case "$c" in
      1) run_action "后台启动" cmd_start ;;
      2) clear_screen; echo "消防教室云端 · 前台启动"; echo "----------------------------------------"; cmd_start_fg || true; pause_back ;;
      3) run_action "杀死进程" cmd_stop ;;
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
消防教室云端 API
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
