# -*- coding: utf-8 -*-
"""列出 i18n.STRINGS 里没有被任何源码引用的 key（只读，不改文件）。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.stdout.reconfigure(encoding="utf-8")

import i18n  # noqa: E402

FILES = ["app/main.py", "app/dataio.py", "app/viz.py", "app/theme.py",
         "app/userconf.py", "launcher.py"]

# 「被引用」的判定：key 以引号字符串出现在任何业务源码里（覆盖 tr("x")、
# {"keep": "missing_keep"} 这类字典字面量、以及 guide HTML 之外的调用）。
blob = ""
for rel in FILES:
    p = ROOT / rel
    if p.is_file():
        blob += p.read_text(encoding="utf-8") + "\n"

used = set(re.findall(r"['\"]([A-Za-z][A-Za-z0-9_]*)['\"]", blob))

unused = sorted(k for k in i18n.STRINGS if k not in used)
print(f"未被引用：{len(unused)}")
for i in range(0, len(unused), 6):
    print("  " + "  ".join(f"{k:<28}" for k in unused[i:i + 6]))

# 这些 key 在选项映射里已经有了（重复定义）
dups = []
for name in ("CHART_LABELS", "AGG_LABELS", "ERROR_LABELS", "PALETTE_LABELS",
             "SIZE_LABELS", "FONT_LABELS", "CANVAS_LABELS"):
    mapping = getattr(i18n, name)
    for k in mapping:
        if k in i18n.STRINGS:
            dups.append((name, k))
print(f"\n与选项映射重复的 key：{len(dups)}")
for n, k in dups:
    print(f"  {n}.{k}")
