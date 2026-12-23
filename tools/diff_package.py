# -*- coding: utf-8 -*-
"""
对比 vendor/site-packages 源目录 与 交付 zip 里的内容，
列出**被排除规则误伤**的路径（快版：一次遍历 + 计数）。

为什么必须查这个：
排除规则写宽了，开发机上看不出来（文件本来就在），
只有拿 zip 和源目录逐条对比才会暴露。
"""
from __future__ import annotations

import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

SRC = Path(r"F:\expviz\vendor\site-packages")
ZIP = Path(r"F:\expviz\dist\实验数据可视化工具-v1.0.zip")

sys.stdout.reconfigure(encoding="utf-8")


def wanted(rel: str) -> bool:
    if rel.startswith("bin/"):
        return False
    if "__pycache__" in rel:
        return False
    if rel.endswith((".pyc", ".pyo")):
        return False
    return True


z = zipfile.ZipFile(ZIP)
PREFIX = "vendor/site-packages/"
in_zip = {n[len(PREFIX):] for n in z.namelist() if n.startswith(PREFIX)}

src_files: list[str] = []
for p in SRC.rglob("*"):
    if p.is_file():
        rel = p.relative_to(SRC).as_posix()
        if wanted(rel):
            src_files.append(rel)

missing = [rel for rel in src_files if rel not in in_zip]

print(f"源目录应打包文件数：{len(src_files)}")
print(f"zip 内文件数：{len([n for n in in_zip if not n.endswith('/')])}")
print(f"被排除的文件数：{len(missing)}")

total_per_dir: Counter = Counter()
for rel in src_files:
    parts = rel.split("/")
    for i in range(1, len(parts)):
        total_per_dir["/".join(parts[:i])] += 1

missing_per_dir: Counter = Counter()
for rel in missing:
    parts = rel.split("/")
    for i in range(1, len(parts)):
        missing_per_dir["/".join(parts[:i])] += 1

full_gone = [(d, total_per_dir[d]) for d in missing_per_dir
             if missing_per_dir[d] == total_per_dir[d]]
print(f"\n**整个目录被吞掉**（{len(full_gone)} 个）：")
for d, n in sorted(full_gone):
    print(f"  {d}   ({n} 个文件)")

by_pkg = Counter(rel.split("/")[0] for rel in missing)
print(f"\n按顶层包统计被排除数量（前 25）：")
for pkg, n in by_pkg.most_common(25):
    ex = next(r for r in missing if r.startswith(pkg + "/"))
    print(f"  {pkg:<26} {n:>5}   例：{ex}")

print("\n被排除的非目录型文件（前 30）：")
plain = [r for r in missing if "/" not in r]
for r in plain[:30]:
    print("  " + r)
print(f"  （共 {len(plain)} 个）")
