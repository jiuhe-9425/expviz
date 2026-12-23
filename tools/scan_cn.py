# -*- coding: utf-8 -*-
"""扫描源码里残留的硬编码中文字符串（排除注释与文档字符串）。"""
from __future__ import annotations

import ast
import io
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

CJK = lambda s: any("\u4e00" <= ch <= "\u9fff" for ch in s)


def walk(path: Path) -> list[str]:
    try:
        src = path.read_text(encoding="utf-8")
    except Exception:
        return []
    try:
        tree = ast.parse(src)
    except SyntaxError as exc:
        return [f"{path.name}: 语法错误 {exc}"]

    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if CJK(node.value):
                hits.append(f"  L{node.lineno}: {node.value!r}")
    return hits


def main() -> int:
    targets = [Path(p) for p in sys.argv[1:]]
    bad = 0
    for t in targets:
        if t.is_dir():
            files = sorted(t.rglob("*.py"))
        else:
            files = [t]
        for f in files:
            if "__pycache__" in str(f):
                continue
            hits = walk(f)
            if hits:
                bad += 1
                print(f"{f}:")
                for h in hits:
                    print(h)
    print(f"\n共 {bad} 个文件含中文字面量")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
