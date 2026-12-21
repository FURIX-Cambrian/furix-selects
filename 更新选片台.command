#!/bin/bash
# FURIX SELECTS · macOS 更新器
# 双击即可：从 GitHub 拉最新版本包，覆盖程序文件，然后重新启动选片台
set -e
cd "$(dirname "$0")"

. "./updater.sh"
furix_updater_main
