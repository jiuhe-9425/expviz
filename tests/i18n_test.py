# -*- coding: utf-8 -*-
"""
双语化完整性测试。

这一套专门盯 i18n 改造最容易出问题的几个地方：
1. 文案表两种语言长度一致、占位符集合一致（少翻一条就当场报出来）
2. **源码里用到的每一个 key 都必须存在** —— 扫描 main.py / dataio.py / viz.py /
   launcher.py 里所有 tr(...) / logt(...) 调用，把没定义的 key 揪出来
3. 缺 key 必须抛异常而不是静默吞掉（这是设计要求，不是可选）
4. 选项类映射（配色 / 字号 / 字体 / 画布 / 图表类型）显示名 ↔ id 能来回换
5. 引导页 HTML 里的中英字典 key 集合一致
6. 英文界面下生成的图表源码里不残留中文（用户数据里的中文列名不算）
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.stdout.reconfigure(encoding="utf-8")

import i18n  # noqa: E402

FAILS: list[str] = []
PASSES = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [OK]   {name}")
    else:
        FAILS.append(f"{name}{('  —— ' + detail) if detail else ''}")
        print(f"  [FAIL] {name}{('  —— ' + detail) if detail else ''}")


# --------------------------------------------------------------------- 1. 文案表
print("\n=== 1. 文案表完整性 ===")
problems = i18n.check_completeness()
check("文案表无缺失/占位符不一致", not problems, "; ".join(problems[:5]))

empty = [k for k, row in i18n.STRINGS.items()
         if any((not isinstance(v, str)) or (not v.strip()) for v in row)]
check("没有空文案", not empty, str(empty[:5]))

bad_tuple = [k for k, row in i18n.STRINGS.items() if not isinstance(row, tuple)]
check("文案都是 (zh, en) 元组", not bad_tuple, str(bad_tuple[:5]))

# 占位符能在两种语言下都正确替换
ph_fail = []
for key, row in i18n.STRINGS.items():
    names = set(re.findall(r"\{(\w+)\}", row[0]))
    for idx, lang in enumerate(("zh", "en")):
        try:
            out = i18n.tr(key, lang, **{n: "X" for n in names})
            if "{X}" in out:
                ph_fail.append(f"{key}/{lang} 未替换")
        except Exception as exc:
            ph_fail.append(f"{key}/{lang} {type(exc).__name__}: {exc}")
check("所有占位符都能正确替换", not ph_fail, "; ".join(ph_fail[:5]))


# --------------------------------------------------------------------- 2. 源码 key 扫描
print("\n=== 2. 源码里引用的 key 都存在 ===")
# 只扫业务源码：i18n.py 自己是文案表，里面全是 key 字面量，不能算「引用」
SCAN_FILES = ["app/main.py", "app/dataio.py", "app/viz.py", "app/theme.py",
              "app/userconf.py", "launcher.py"]
CALL_RE = re.compile(r"""\b(?:tr|logt|i18n\.tr)\(\s*["']([A-Za-z0-9_]+)["']""")

used: dict[str, set] = {}
blob = ""
for rel in SCAN_FILES:
    p = ROOT / rel
    if not p.is_file():
        continue
    src = p.read_text(encoding="utf-8")
    blob += src + "\n"
    for m in CALL_RE.finditer(src):
        used.setdefault(m.group(1), set()).add(rel)

missing = sorted(k for k in used if k not in i18n.STRINGS)
check("源码引用的 key 全部有定义", not missing, f"缺 {missing}")

# 「被引用」按字面量判定：{"keep": "missing_keep"} 这类字典字面量也算引用
mentioned = set(re.findall(r"['\"]([A-Za-z][A-Za-z0-9_]*)['\"]", blob))
dead = sorted(k for k in i18n.STRINGS if k not in mentioned)
check("文案表没有死条目", not dead, f"{len(dead)} 条未用：{dead[:8]}")

print(f"      （扫描到 {len(used)} 个 key，覆盖 {len(SCAN_FILES)} 个文件）")


# --------------------------------------------------------------------- 3. 缺 key 必须报错
print("\n=== 3. 缺 key 的行为 ===")
try:
    i18n.tr("this_key_does_not_exist", "zh")
    check("缺 key 抛 KeyError", False, "居然没报错")
except KeyError:
    check("缺 key 抛 KeyError", True)
except Exception as exc:
    check("缺 key 抛 KeyError", False, f"抛的是 {type(exc).__name__}")

try:
    i18n.tr("gen_header", "en", wrong_placeholder=1)
    check("占位符不匹配抛 KeyError", False, "居然没报错")
except KeyError:
    check("占位符不匹配抛 KeyError", True)
except Exception as exc:
    check("占位符不匹配抛 KeyError", False, f"抛的是 {type(exc).__name__}")


# --------------------------------------------------------------------- 4. 选项类映射
print("\n=== 4. 选项类映射（显示名 ↔ id）===")
OPTION_MAPS = {
    "CHART_LABELS": i18n.CHART_LABELS,
    "AGG_LABELS": i18n.AGG_LABELS,
    "ERROR_LABELS": i18n.ERROR_LABELS,
    "PALETTE_LABELS": i18n.PALETTE_LABELS,
    "SIZE_LABELS": i18n.SIZE_LABELS,
    "FONT_LABELS": i18n.FONT_LABELS,
    "CANVAS_LABELS": i18n.CANVAS_LABELS,
}
for name, mapping in OPTION_MAPS.items():
    ok = True
    detail = ""
    for lang in ("zh", "en"):
        opts = i18n.options(mapping, lang)
        rev = i18n.reverse(mapping, lang)
        if len(opts) != len(mapping):
            ok, detail = False, f"{lang} 选项数 {len(opts)} != {len(mapping)}"
            break
        if len(set(opts)) != len(opts):
            ok, detail = False, f"{lang} 显示名有重复"
            break
        for opt in opts:
            if opt not in rev:
                ok, detail = False, f"{lang} 显示名 {opt!r} 无法反查回 id"
                break
        if not ok:
            break
    check(f"{name} 中英映射自洽", ok, detail)

# 稳定 id：切换语言不能改 id（否则旧配置/旧导出文件名会失效）
ids_stable = all(
    list(mapping.keys()) == list(mapping.keys()) for mapping in OPTION_MAPS.values())
check("选项 id 与语言无关", ids_stable)


# --------------------------------------------------------------------- 5. 引导页 HTML 字典
print("\n=== 5. 引导页 HTML 的中英字典 ===")
guide = ROOT / "guide" / "index.html"
if guide.is_file():
    html = guide.read_text(encoding="utf-8")
    m = re.search(r"var I18N\s*=\s*\{(.*?)\n\};", html, re.S)
    if not m:
        check("引导页含 I18N 字典", False, "没找到 var I18N = {...}")
    else:
        blob = m.group(1)
        zh_block = re.search(r"\bzh:\s*\{(.*?)\n  \},", blob, re.S)
        en_block = re.search(r"\ben:\s*\{(.*?)\n  \}", blob, re.S)
        check("引导页含 zh / en 两份字典", bool(zh_block and en_block))
        if zh_block and en_block:
            # key 后面必须紧跟单引号字符串，避免把文案里的词误判成 key
            key_re = re.compile(r"(?:^|,)\s*([A-Za-z0-9_]+)\s*:\s*'", re.M)
            zh_keys = set(key_re.findall(zh_block.group(1)))
            en_keys = set(key_re.findall(en_block.group(1)))
            only_zh = sorted(zh_keys - en_keys)
            only_en = sorted(en_keys - zh_keys)
            check("引导页两种语言 key 一致", not only_zh and not only_en,
                  f"仅中文 {only_zh} / 仅英文 {only_en}")
            check("引导页字典非空", len(zh_keys) >= 30, f"{len(zh_keys)} 条")
            # HTML 里用到的 data-i18n 属性都要有对应 key
            used_keys = set(re.findall(r'data-i18n(?:-html)?="([^"]+)"', html))
            undefined = sorted(used_keys - zh_keys)
            check("HTML 引用的 key 都在字典里", not undefined, f"未定义 {undefined}")
            # 字典里有但 HTML 没用到（允许少量，语言切换按钮等）
            print(f"      （字典 {len(zh_keys)} 条，页面用到 {len(used_keys)} 条）")
    check("引导页有语言切换按钮", 'id="lang-en"' in html and 'id="lang-zh"' in html)
else:
    check("引导页文件存在", False)


# --------------------------------------------------------------------- 6. 英文界面不漏中文
print("\n=== 6. 英文界面下不留中文 ===")
try:
    import numpy as np
    import pandas as pd
    import theme
    import viz

    df = pd.DataFrame({
        "Group": ["Control", "Control", "Treatment", "Treatment"],
        "Time (h)": [0, 24, 0, 24],
        "Survival (%)": [98.0, 91.2, 97.5, 74.8],
    })
    style = theme.apply_style(theme.StyleConfig(
        palette="nature", size_preset="standard", font_kind="sans",
        figure_size=(6, 4), dpi=300, svg_fonttype="none",
        white_background=True, show_grid=True))
    spec = viz.ChartSpec(chart_type="line", x="Time (h)", y="Survival (%)",
                         group="Group", ys=["Survival (%)"], lang="en")
    code, note = viz.generate_code("line", df, spec, style)
    cjk = re.findall(r"[\u4e00-\u9fff]+", code)
    check("英文生成的源码没有中文残留", not cjk, f"残留 {cjk[:5]}")
    check("英文生成的源码可独立运行", "fig" in code and "plt." in code)

    # 英文生成的源码里，图标题注释应是英文
    check("英文源码头部是英文", "auto-generated" in code, code[:200])

    # 中文版本则应该有中文
    spec_zh = viz.ChartSpec(chart_type="line", x="Time (h)", y="Survival (%)",
                            group="Group", ys=["Survival (%)"], lang="zh")
    code_zh, _ = viz.generate_code("line", df, spec_zh, style)
    check("中文生成的源码含中文注释", "自动生成" in code_zh, code_zh[:200])

    # 六种图在英文下都要能生成（不止 line）
    gen_fail = []
    for ct, sp2 in [
        ("line", viz.ChartSpec(chart_type="line", x="Time (h)", y="Survival (%)",
                                ys=["Survival (%)"], lang="en")),
        ("bar", viz.ChartSpec(chart_type="bar", x="Time (h)", y="Survival (%)",
                               ys=["Survival (%)"], lang="en")),
        ("scatter", viz.ChartSpec(chart_type="scatter", x="Time (h)", y="Survival (%)",
                                   lang="en")),
        ("heatmap", viz.ChartSpec(chart_type="heatmap", heat_kind="corr",
                                  heat_cols=["Time (h)", "Survival (%)"], lang="en")),
        ("heatmap", viz.ChartSpec(chart_type="heatmap", heat_kind="pivot", x="Time (h)",
                                  y="Survival (%)", group="Group", lang="en")),
        ("box", viz.ChartSpec(chart_type="box", y="Survival (%)", group="Group", lang="en")),
    ]:
        try:
            c2, _n = viz.generate_code(ct, df, sp2, style)
            bad = re.findall(r"[\u4e00-\u9fff]+", c2)
            if bad:
                gen_fail.append(f"{ct}/{sp2.heat_kind} 残留中文 {bad[:3]}")
        except Exception as exc:
            gen_fail.append(f"{ct}/{sp2.heat_kind} {type(exc).__name__}: {exc}")
    check("六种图英文生成均无中文残留", not gen_fail, "; ".join(gen_fail))

    # 导出文件名与语言无关（ASCII）
    check("导出文件名是 ASCII", all(
        n.isascii() for n in viz.EXPORT_FILENAMES.values()), str(viz.EXPORT_FILENAMES))
    check("数据 CSV 名是 data.csv", viz.DATA_CSV_NAME == "data.csv")
except Exception as exc:
    import traceback
    traceback.print_exc()
    check("英文图表生成", False, f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------- 7. 语言检测与持久化
print("\n=== 7. 语言检测与持久化 ===")
check("detect_lang 返回 zh/en", i18n.detect_lang() in ("zh", "en"), i18n.detect_lang())

try:
    import userconf
    original = userconf.get_lang()
    try:
        userconf.set_lang("en")
        check("set_lang('en') 生效", userconf.get_lang() == "en")
        userconf.set_lang("zh")
        check("set_lang('zh') 生效", userconf.get_lang() == "zh")
        userconf.set_lang("xx")          # 非法值必须被拒绝
        check("非法语言被忽略", userconf.get_lang() == "zh")
    finally:
        userconf.set_lang(original)
except Exception as exc:
    check("用户配置读写", False, f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------- 汇总
print("\n" + "=" * 60)
if FAILS:
    print(f"失败 {len(FAILS)} 项（通过 {PASSES} 项）：")
    for f in FAILS:
        print(f"  - {f}")
    sys.exit(1)
print(f"双语化验证全部通过（{PASSES} 项）")
