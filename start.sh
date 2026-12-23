#!/bin/sh
# ============================================================
#  实验数据可视化工具 · macOS / Linux 启动入口
#  首次运行会弹出浏览器引导页；完成一次之后直接启动。
# ============================================================
set -e
HERE=$(cd "$(dirname "$0")" && pwd)

PY=""
for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1; then
        if "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)' >/dev/null 2>&1; then
            PY="$c"
            break
        fi
    fi
done

if [ -z "$PY" ]; then
    echo "未检测到 Python 3.9+，请先安装 Python 后重试。"
    echo "No Python 3.9+ was found. Please install Python and try again."
    if command -v xdg-open >/dev/null 2>&1; then
        xdg-open "$HERE/guide/index.html" || true
    elif command -v open >/dev/null 2>&1; then
        open "$HERE/guide/index.html" || true
    fi
    exit 1
fi

exec "$PY" "$HERE/launcher.py" --first-run
