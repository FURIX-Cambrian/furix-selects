#!/bin/bash
# FURIX SELECTS · 更新逻辑（macOS）
# 「更新选片台.command」直接调用本文件里的 main；「启动选片台.command」会加载这里的函数做启动自动检查。
#
# 可选环境变量（测试 / 排障用）：
#   FURIX_UPDATE_BASE        覆盖更新源地址（默认 GitHub 最新 Release 的固定资产目录）
#   FURIX_NO_UI=1            不弹窗，只输出文字
#   FURIX_UPDATE_YES=1       不询问，直接更新
#   FURIX_NO_RESTART=1       更新完成后不自动启动选片台

FURIX_UPDATE_DEFAULT_BASE="https://github.com/FURIX-Cambrian/furix-selects/releases/latest/download"

furix_update_base() {
  if [ -n "$FURIX_UPDATE_BASE" ]; then
    printf '%s' "${FURIX_UPDATE_BASE%/}"
  else
    printf '%s' "$FURIX_UPDATE_DEFAULT_BASE"
  fi
}

furix_local_version() {
  if [ -f VERSION ]; then
    tr -d ' \r\n\t' < VERSION | sed 's/^[vV]//'
    return 0
  fi
  # 旧版还没有 VERSION 文件：从首页页脚读版本号
  /usr/bin/python3 - <<'PY' 2>/dev/null || true
import re
try:
    s = open("index.html", encoding="utf-8").read()
    m = re.search(r"FURIX SELECTS[^\r\n<]*?v(\d+(?:\.\d+)+)", s)
    print(m.group(1) if m else "")
except Exception:
    print("")
PY
}

furix_remote_version() {
  local base
  base=$(furix_update_base)
  /usr/bin/curl -fsSL --max-time 4 "$base/version.txt" 2>/dev/null | tr -d ' \r\n\t' | sed 's/^[vV]//'
}

furix_version_newer() {
  # $1 本机版本  $2 远端版本；远端更新返回 0，否则 1
  /usr/bin/python3 - "$1" "$2" <<'PY'
import re
import sys

def parse(s):
    s = (s or "").strip().lstrip("vV")
    if not re.match(r"^\d+(\.\d+)*$", s or ""):
        return None
    return [int(x) for x in s.split(".")]

def pad(a, n):
    return a + [0] * (n - len(a))

remote = parse(sys.argv[2])
local = parse(sys.argv[1])
if remote is None:
    sys.exit(1)
if local is None:
    sys.exit(0)
n = max(len(remote), len(local))
sys.exit(0 if pad(remote, n) > pad(local, n) else 1)
PY
}

furix_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

furix_message() {
  local msg="$1"
  if [ -n "$FURIX_NO_UI" ]; then
    echo "$msg"
    return 0
  fi
  local esc
  esc=$(furix_escape "$msg")
  /usr/bin/osascript -e "display dialog \"$esc\" buttons {\"好\"} default button \"好\" with title \"FURIX SELECTS\"" >/dev/null 2>&1 || echo "$msg"
  return 0
}

furix_confirm() {
  local msg="$1"
  if [ "$FURIX_UPDATE_YES" = "1" ]; then
    return 0
  fi
  if [ -n "$FURIX_NO_UI" ]; then
    echo "$msg"
    return 1
  fi
  local esc out
  esc=$(furix_escape "$msg")
  out=$(/usr/bin/osascript -e "display dialog \"$esc\" buttons {\"稍后\", \"现在更新\"} default button \"现在更新\" cancel button \"稍后\" with title \"FURIX SELECTS\"" 2>/dev/null) || return 1
  case "$out" in
    *现在更新*) return 0 ;;
    *) return 1 ;;
  esac
}

furix_stop_server() {
  if [ ! -f .server.json ]; then
    return 0
  fi
  local pid
  pid=$(/usr/bin/python3 - <<'PY' 2>/dev/null || true
import json
try:
    print(json.load(open(".server.json")).get("pid", ""))
except Exception:
    print("")
PY
)
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
    sleep 0.3
  fi
  rm -f .server.json
}

furix_apply_update() {
  local version="$1"
  local base tmp zip src
  base=$(furix_update_base)
  tmp=$(mktemp -d 2>/dev/null || mktemp -d -t furix-update) || return 1
  zip="$tmp/FURIX.zip"

  if ! /usr/bin/curl -fsSL --max-time 120 -o "$zip" "$base/FURIX.zip" >/dev/null 2>&1; then
    rm -rf "$tmp"
    return 1
  fi
  if ! /usr/bin/unzip -q -o "$zip" -d "$tmp/unpack" >/dev/null 2>&1; then
    rm -rf "$tmp"
    return 1
  fi

  # 在解压结果里找真正能跑的那一层（index.html + js/app.js）
  src=$(/usr/bin/python3 - "$tmp/unpack" <<'PY' 2>/dev/null || true
import os
import sys

root = sys.argv[1]
for d, _dirs, files in os.walk(root):
    if "index.html" in files and os.path.isfile(os.path.join(d, "js", "app.js")):
        print(d)
        break
PY
)
  if [ -z "$src" ]; then
    rm -rf "$tmp"
    return 1
  fi

  furix_stop_server

  # 合并覆盖：只覆盖包里的文件，不删除安装目录里别的东西（.server*、项目文件等）
  if ! /bin/cp -Rp "$src/." . ; then
    rm -rf "$tmp"
    return 1
  fi
  rm -rf "$tmp"
  return 0
}

furix_updater_main() {
  local local_version remote_version question
  local_version=$(furix_local_version)
  remote_version=$(furix_remote_version)

  if [ -z "$remote_version" ]; then
    furix_message "检查更新失败：没联网，或 GitHub 暂时打不开。当前版本 v${local_version:-未知}，程序文件没有改动。"
    exit 1
  fi

  if ! furix_version_newer "$local_version" "$remote_version"; then
    furix_message "当前已是最新版本 v${local_version:-$remote_version}。"
    exit 0
  fi

  question="发现新版本 v$remote_version（当前 v${local_version:-未知}）。现在更新吗？更新时会短暂关闭选片台，照片和项目文件不受影响。"
  if ! furix_confirm "$question"; then
    echo "已取消更新。"
    exit 0
  fi

  echo "正在下载 v$remote_version ..."
  if ! furix_apply_update "$remote_version"; then
    furix_message "更新失败，程序文件保持原样。请检查网络后再试一次。"
    exit 1
  fi

  furix_message "已更新到 v$remote_version。"

  if [ -z "$FURIX_NO_RESTART" ] && [ -f "启动选片台.command" ]; then
    nohup /bin/bash "./启动选片台.command" >/dev/null 2>&1 &
  fi
  exit 0
}
