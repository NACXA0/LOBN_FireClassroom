#!/usr/bin/env bash
# 消防教室入口：云端 API 在 server/；小程序用微信开发者工具打开本目录
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$ROOT/server/START.sh" "$@"
