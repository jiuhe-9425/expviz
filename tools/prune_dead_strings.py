# -*- coding: utf-8 -*-
"""
从 app/i18n.py 的 STRINGS 表里删掉「已经没有引用」的文案条目。

为什么要清理：
- 引导页的文案已经整体搬进 guide/index.html 的 I18N 字典，
  Python 这边留着 40 多条同名近义条目 → 两份文案迟早会漂移。
- 选项类文案（聚合方式 / 误差棒 / 配色 …）本来就有独立的映射表，
  STRINGS 里再留一份同内容不同 key 的条目纯属重复。

做法：用 ast 找到每个待删 key 在源文件里的精确行号区间，按行删除，
不重新格式化整个文件（避免 diff 变成全文件重写）。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.stdout.reconfigure(encoding="utf-8")

import i18n  # noqa: E402

TARGET = ROOT / "app" / "i18n.py"
SCAN_FILES = ["app/main.py", "app/dataio.py", "app/viz.py", "app/theme.py",
               "app/userconf.py", "launcher.py"]

# 判定「被引用」：key 以引号字符串出现在任何业务源码里。
# 这样 {"keep": "missing_keep"} 这种字典字面量里的 key 也能算上。
blob = ""
for rel in SCAN_FILES:
    p = ROOT / rel
    if p.is_file():
        blob += p.read_text(encoding="utf-8") + "\n"
used = set(re.findall(r"['\"]([A-Za-z][A-Za-z0-9_]*)['\"]", blob))

dead = sorted(k for k in i18n.STRINGS if k not in used)
if not dead:
    print("没有需要清理的条目")
    raise SystemExit(0)

src = TARGET.read_text(encoding="utf-8")
tree = ast.parse(src)
lines = src.splitlines(keepends=True)

# 找到 STRINGS = {...} 的 Dict 节点
strings_node = None
for node in ast.walk(tree):
    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if "STRINGS" in names:
            strings_node = node.value
            break
if strings_node is None:
    raise SystemExit("找不到 STRINGS 字典")

drop_lines: set[int] = set()
removed: list[str] = []
for k_node, v_node in zip(strings_node.keys, strings_node.values):
    if not isinstance(k_node, ast.Constant):
        continue
    key = k_node.value
    if key not in dead:
        continue
    start = k_node.lineno - 1
    end = v_node.end_lineno
    # 行尾可能还有逗号，一并处理
    for i in range(start, end):
        drop_lines.add(i)
    removed.append(key)

new_lines = [l for i, l in enumerate(lines) if i not in drop_lines]
new_src = "".join(new_lines)

# 自检：删完还能 import，且确实少了这些 key
new_src = re.sub(r"\n{3,}", "\n\n\n", new_src)
compile(new_src, str(TARGET), "exec")

ns: dict = {}
exec(compile(new_src, str(TARGET), "exec"), ns)
new_strings = ns["STRINGS"]
still = [k for k in removed if k in new_strings]
if still:
    raise SystemExit(f"删除失败，仍存在：{still}")

# 原有 key 一个都不能少
lost = [k for k in i18n.STRINGS if k not in dead and k not in new_strings]
if lost:
    raise SystemExit(f"误删：{lost}")

TARGET.write_text(new_src, encoding="utf-8")
print(f"已删除 {len(removed)} 条死文案：")
for i in range(0, len(removed), 5):
    print("  " + "  ".join(f"{k:<26}" for k in removed[i:i + 5]))
print(f"\nSTRINGS 从 {len(i18n.STRINGS)} 条降到 {len(new_strings)} 条")
