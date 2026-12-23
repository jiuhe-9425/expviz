# -*- coding: utf-8 -*-
"""
针对外部代码审查报告的**回归测试**。

每一条都对着报告里的原话写断言，断言的是**产物 / 真实行为**，
不是「函数返回了某个值」。

覆盖：
- H2  shutdown() 必须把 guide_server 置空（否则 launcher 永不退出）
- H3  图标题 / X 轴标题 / Y 轴标题必须真的进到图里
- H4  内嵌 CSV 的反斜杠必须转义，且数据一字不差
- M1  fill 必须是组内均值（没有分组列时退回整列均值）
- M2  分组列必须能当 X 轴
- M3  导出的 data.csv 不能多出索引列
- M4  lock_file() 绝不返回错版本的锁
- L2  上传控件必须放行 .xlsm / .xltx
- L3  日志路径不能拼成 logs/launcher.log/streamlit.log
- L4  生成源码里的括号和 of 必须跟着界面语言走
- 离线可用性提示必须区分「包里有 wheel」和「当前版本能离线装」
  （2026-12-23 外部审查指出：引导页原来只看 offline_wheels，
    3.9/3.10/3.14 的用户会被告知「无需联网」，而那些版本其实会走在线安装）
- 桌面快捷方式双击后必须有可见反馈，且不能白等
  （2026-12-23 用户反馈「双击快捷方式打不开」：实测有两个叠加原因 ——
    端口探测 18.1 秒死等 + 静默模式全程无界面 + 交付包不带预编译字节码）

（H1 在 tests/cmd_launcher_test.py，L1 / L5 在 tests/e2e_test.py。）
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(APP))

# 优先用交付用的依赖（vendor/site-packages），而不是开发机环境里装的那些
VENDOR = ROOT / "vendor" / "site-packages"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))

import numpy as np
import pandas as pd

import dataio
import i18n
import theme
import viz

FAIL = []
PASSES = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [OK]   {name}")
    else:
        FAIL.append(name)
        print(f"  [FAIL] {name} {('—— ' + detail) if detail else ''}")


def style():
    return theme.apply_style(theme.StyleConfig())


# --------------------------------------------------------------------- H2
def test_h2_shutdown_clears_server():
    print("\n=== H2. shutdown() 必须把 guide_server 置空 ===")
    import launcher
    from http.server import ThreadingHTTPServer
    import threading
    import time

    srv = ThreadingHTTPServer(("127.0.0.1", 0), launcher.GuideHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    launcher.guide_server = srv
    check("引导服务器已启动", launcher.guide_server is not None)

    # 模拟 /api/quit：起一个线程调 shutdown()
    t = threading.Thread(target=launcher.shutdown, daemon=True)
    t.start()
    t.join(timeout=10)

    check("shutdown() 之后 guide_server 是 None",
          launcher.guide_server is None,
          "不置空的话，run_guide() 里 while guide_server is not None 永远转下去，"
          "launcher 进程赖着不走，黑窗口不关")

    # 那个 while 循环必须真的能退出
    deadline = time.time() + 5
    while launcher.guide_server is not None and time.time() < deadline:
        time.sleep(0.05)
    check("run_guide 的等待循环能退出", launcher.guide_server is None)

    # 端口必须被释放（shutdown 只停循环，不关套接字）
    time.sleep(0.3)
    import socket
    free = True
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
    except OSError:
        free = False
    check("引导页端口已释放（server_close 也调了）", free,
          f"{port} 仍被占着，下次启动只能换端口")


# --------------------------------------------------------------------- H3
def test_h3_title_and_labels():
    print("\n=== H3. 图标题 / X 轴标题 / Y 轴标题必须真的进到图里 ===")
    st = style()
    df = pd.DataFrame({
        "时间": [0, 1, 2, 3],
        "指标": [1.0, 2.0, 3.0, 4.0],
    })
    spec = viz.ChartSpec(chart_type="line", x="时间", ys=["指标"],
                          title="我的图标题", x_label="我的X轴", y_label="我的Y轴")
    fig, code = viz.render("line", df, spec, st)
    ax = fig.axes[0]
    check("图标题生效", ax.get_title() == "我的图标题", repr(ax.get_title()))
    check("X 轴标题生效", ax.get_xlabel() == "我的X轴", repr(ax.get_xlabel()))
    check("Y 轴标题生效", ax.get_ylabel() == "我的Y轴", repr(ax.get_ylabel()))
    check("生成的源码里带上了标题",
          "我的图标题" in code and "我的X轴" in code and "我的Y轴" in code)

    # 界面侧栏的三个输入框必须真的写进 ChartSpec（曾经只进了 StyleConfig）
    main_src = (APP / "main.py").read_text(encoding="utf-8")
    check("main.py 把侧边栏标题写进 spec",
          'spec.title = cfg["title"]' in main_src,
          "只写进 StyleConfig 的话，viz.py 读不到 → 静默失效")
    check("main.py 把侧边栏 X/Y 标题写进 spec",
          'spec.x_label = cfg["x_label"]' in main_src
          and 'spec.y_label = cfg["y_label"]' in main_src)

    # 源码里不许残留旧的全角括号
    check("生成源码没有混入全角括号", "（" not in code and "）" not in code,
          "全角括号会出现在英文界面导出的源码里")


# --------------------------------------------------------------------- H4
def test_h4_backslash_escaping():
    print("\n=== H4. 内嵌 CSV 的反斜杠必须转义 ===")
    st = style()
    nasty = [
        "C:\\users",
        "C:\\new\\folder",
        "a\\b",
        "end\\",
        "C:\\temp\\x.txt",
        "C:\\u0041",
    ]
    df = pd.DataFrame({
        "路径": nasty,
        "值": [1, 2, 3, 4, 5, 6],
    })
    spec = viz.ChartSpec(chart_type="line", x="路径", ys=["值"])
    try:
        fig, code = viz.render("line", df, spec, st)
        check("含反斜杠的数据能出图", fig is not None)
    except Exception as exc:
        check("含反斜杠的数据能出图", False, f"{type(exc).__name__}: {exc}")
        return

    # 数据必须一字不差地还原
    ns = {"__name__": "expviz_regression"}
    exec(compile(code, "<expviz-regression>", "exec"), ns)
    got = list(ns["df"]["路径"])
    check("反斜杠数据一字不差地还原", got == nasty, f"{got} != {nasty}")

    # 生成源码必须能独立运行（语法层面也不能挂）
    outdir = Path(tempfile.mkdtemp(prefix="expviz_h4_"))
    script = outdir / "backslash.py"
    script.write_text(code, encoding="utf-8")
    env = os.environ.copy()
    env["MPLBACKEND"] = "Agg"
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run([sys.executable, str(script)], cwd=str(outdir),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=180, env=env)
    check("含反斜杠的源码可独立运行", r.returncode == 0, (r.stderr or "")[-400:])

    # 转义本身也要看一眼：源码里的反斜杠必须是成对的
    check("源码里反斜杠已转义（没有裸的 \\u 序列）",
          "\\u0041" not in code.replace("\\\\u0041", ""),
          "裸 \\uXXXX 会被 Python 当成 unicode 转义")


# --------------------------------------------------------------------- M1
def test_m1_fill_group_mean():
    print("\n=== M1. fill 必须是组内均值 ===")
    df = pd.DataFrame({
        "分组": ["A", "A", "A", "B", "B", "B"],
        "值": [10.0, 20.0, np.nan, 100.0, 200.0, 300.0],
    })
    cleaned, rep = dataio.clean_table(df, missing_strategy="fill")
    filled = float(cleaned.loc[2, "值"])
    check("缺失值用组内均值填充（A 组均值 = 15）", abs(filled - 15.0) < 1e-9,
          f"实际 {filled}；整列均值会是 {df['值'].mean():.4f}，那是错的")
    check("清洗报告说明了用哪一列做组内均值",
          any("分组" in n for n in rep.notes), str(rep.notes))
    check("没有残留缺失", int(cleaned["值"].isna().sum()) == 0)

    # 没有分组列时退回整列均值，并且报告要说清楚
    df2 = pd.DataFrame({"值": [10.0, 20.0, np.nan]})
    c2, r2 = dataio.clean_table(df2, missing_strategy="fill")
    check("无分组列时用整列均值", abs(float(c2.loc[2, "值"]) - 15.0) < 1e-9,
          str(c2["值"].tolist()))
    check("无分组列时报告说的是整列均值",
          any("均值" in n for n in r2.notes), str(r2.notes))

    # 被强制转成缺失的原始值，要说出来
    # 注意：只有「像数值列」才触发转换（>=80% 的值是数字），
    # 所以这里给 10 个值、其中 1 个是 "abc"
    df3 = pd.DataFrame({"列": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "abc"]})
    _c3, r3 = dataio.clean_table(df3)
    check("无法识别的原始值被记为缺失并写进报告",
          r3.numeric_coerced.get("列", 0) == 1, str(r3.numeric_coerced))
    check("强制转缺失这件事写进了清洗报告",
          any("缺失" in n for n in r3.notes), str(r3.notes))


# --------------------------------------------------------------------- M2
def test_m2_x_candidates():
    print("\n=== M2. 分组列必须能当 X 轴 ===")
    df = pd.DataFrame({
        "分组": ["对照"] * 3 + ["处理"] * 3,
        "日期": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"] * 2),
        "指标": [1.0, 2, 3, 4, 5, 6],
    })
    roles = dataio.detect_roles(df)
    check("分组列被识别为分组候选", "分组" in roles.group_candidates,
          str(roles.group_candidates))
    check("分组列同时也在 X 轴候选里", "分组" in roles.x_candidates,
          str(roles.x_candidates))
    check("时间列仍然排最前", roles.x_candidates[0] == "日期",
          str(roles.x_candidates))

    # 柱状图的默认 X 应该是分组列（生物实验最常见的诉求）
    import main as app_main
    xs = roles.x_candidates
    idx = app_main._default_x_index("bar", roles, xs)
    check("柱状图默认 X 是分组列", xs[idx] == "分组", f"默认成了 {xs[idx]!r}")
    idx_line = app_main._default_x_index("line", roles, xs)
    check("折线图默认 X 是时间列", xs[idx_line] == "日期", f"默认成了 {xs[idx_line]!r}")


# --------------------------------------------------------------------- M3
def test_m3_export_csv_no_index():
    print("\n=== M3. 导出的 data.csv 不能多出索引列 ===")
    df = pd.DataFrame({
        "分组": ["A", "B"],
        "时间": [0, 1],
        "指标": [1.0, 2.0],
    })
    spec = viz.ChartSpec(chart_type="line", x="时间", ys=["指标"], group="分组")
    raw = viz.export_data_csv(df, spec).decode("utf-8-sig")
    header = raw.splitlines()[0]
    fields = header.split(",")
    check("表头没有空列名（没有匿名索引列）",
          all(f.strip() for f in fields), repr(header))
    check("表头里没有 Unnamed 列",
          not any("Unnamed" in f for f in fields), repr(header))
    check("列数与数据一致", len(fields) == 3, repr(header))

    # 和内嵌进生成源码的数据对得上
    _code, _note = viz.generate_code("line", df, spec, style())
    ns = {"__name__": "expviz_regression"}
    exec(compile(_code, "<expviz-regression>", "exec"), ns)
    embedded_cols = list(ns["df"].columns)
    check("导出 CSV 与内嵌数据列一致", embedded_cols == fields,
          f"{embedded_cols} vs {fields}")


# --------------------------------------------------------------------- M4
def test_m4_lock_file_exact():
    print("\n=== M4. lock_file() 绝不返回错版本的锁 ===")
    import launcher
    from collections import namedtuple
    from unittest import mock

    VI = namedtuple("VI", "major minor micro releaselevel serial")
    real = sys.version_info

    cur = f"{real.major}.{real.minor}"
    got = launcher.lock_file()
    check(f"当前 Python {cur} 拿到精确匹配的锁",
          got is not None and got.name == f"requirements-py{cur}.txt",
          str(got))

    for fake in ("3.9", "3.10", "3.14"):
        with mock.patch.object(sys, "version_info", VI(int(fake.split(".")[0]),
                                                       int(fake.split(".")[1]),
                                                       0, "final", 0)):
            got = launcher.lock_file()
        check(f"Python {fake} 拿不到别的版本的锁", got is None,
              f"拿到了 {got.name} —— 那个 wheel 的 cp 标签对不上，必然装失败"
              if got is not None else "")


# --------------------------------------------------------------------- 离线可用性
def test_offline_availability_truthful():
    """
    离线可用性提示必须说真话。

    背景（2026-12-23 外部审查 DSH 指出，已确认为真缺陷）：
        引导页原来只看 `offline_wheels`（包里有 wheel 仓库吗），
        于是 3.9 / 3.10 / 3.14 的用户会被告知「无需联网」——
        可那些版本**没有精确匹配的锁**，安装器实际会改走在线。
        离线环境里的用户会先看到「不用联网」，然后卡死在下载上。
    """
    print("\n=== 离线可用性：区分「包里有 wheel」和「本版本能离线装」 ===")
    import launcher
    from collections import namedtuple
    from unittest import mock

    st = launcher.build_status()
    check("状态里有 offline_supported 字段", "offline_supported" in st, str(sorted(st)))
    check("offline_supported 是布尔", isinstance(st.get("offline_supported"), bool))
    check("状态里有 offline_versions（预置的版本范围）",
          isinstance(st.get("offline_versions"), list), str(st.get("offline_versions")))

    real = sys.version_info
    cur = f"{real.major}.{real.minor}"
    check(f"Python {cur}：offline_supported 为真", st.get("offline_supported") is True,
          "本机有精确匹配的锁 + 本地 wheel，应当能离线装")
    check(f"Python {cur}：offline_wheels 也为真", st.get("offline_wheels") is True)

    VI = namedtuple("VI", "major minor micro releaselevel serial")
    for fake in ("3.9", "3.10", "3.14"):
        with mock.patch.object(sys, "version_info", VI(int(fake.split(".")[0]),
                                                       int(fake.split(".")[1]),
                                                       0, "final", 0)):
            sup = launcher.offline_supported()
            wheels = launcher.wheels_available()
        check(f"Python {fake}：offline_supported 为假（没有精确匹配的锁）", sup is False)
        check(f"Python {fake}：offline_wheels 仍为真（包里确实有 wheel 仓库）", wheels is True)
        check(f"Python {fake}：两个字段必须能分开（这条缺陷的核心）", sup != wheels,
              "两个字段同源 → 界面没法告诉用户真相")

    html = (ROOT / "guide" / "index.html").read_text(encoding="utf-8")
    check("引导页判断离线用的是 offline_supported", "s.offline_supported" in html)
    check("引导页不再直接用 offline_wheels 判断",
          "s.offline_wheels ?" not in html,
          "直接用它判断 → 3.9/3.10/3.14 的用户会看到「无需联网」")
    check("引导页有「版本不在预置范围」的文案（中英各一条 + 用到它的代码）",
          html.count("offline_ver_miss") >= 3,
          f"只出现 {html.count('offline_ver_miss')} 次")
    check("文案里的版本范围来自接口，不写死在页面里",
          "s.offline_versions" in html and "{v}" in html,
          "写死版本范围 → 改了锁文件范围，界面就开始说谎")

    # 启动器日志里也不能写死版本范围（同一个事实的第二处来源）
    i18n_src = (APP / "i18n.py").read_text(encoding="utf-8")
    check("启动器日志文案里不写死版本范围",
          "3.11 / 3.12 / 3.13" not in i18n_src and "{v}" in i18n_src,
          "i18n.py 里写死了版本 → 改了锁文件范围，日志就开始说谎")
    check("launcher 把实际预置的版本传进文案",
          "log_no_exact_lock" in (ROOT / "launcher.py").read_text(encoding="utf-8")
          and "offline_versions()" in (ROOT / "launcher.py").read_text(encoding="utf-8"))


# --------------------------------------------------------------------- L2
def test_l2_upload_types():
    print("\n=== L2. 上传控件必须放行 .xlsm / .xltx ===")
    main_src = (APP / "main.py").read_text(encoding="utf-8")
    check("上传控件列出了 xlsm", '"xlsm"' in main_src)
    check("上传控件列出了 xltx", '"xltx"' in main_src)

    # 真造一个 .xlsm 读一遍（dataio 早就支持，是控件把它们挡掉了）
    try:
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["分组", "指标"])
        ws.append(["A", 1.0])
        ws.append(["B", 2.0])
        tmp = Path(tempfile.mkdtemp(prefix="expviz_l2_"))
        p = tmp / "book.xlsm"
        wb.save(str(p))
        res = dataio.read_upload("book.xlsm", p.read_bytes())
        check(".xlsm 能被读进来", res.df.shape == (2, 2), str(res.df.shape))
    except Exception as exc:
        check(".xlsm 能被读进来", False, f"{type(exc).__name__}: {exc}")


# --------------------------------------------------------------------- L3
def test_l3_log_path():
    print("\n=== L3. 日志路径不能拼错 ===")
    src = (ROOT / "launcher.py").read_text(encoding="utf-8")
    check("没有把 streamlit.log 拼到 launcher.log 底下",
          'LOG_FILE / "streamlit.log"' not in src,
          "会变成 logs/launcher.log/streamlit.log")
    check("用的是 LOG_DIR", 'LOG_DIR / "streamlit.log"' in src)


# --------------------------------------------------------------------- L4
def test_l4_generated_code_localized():
    print("\n=== L4. 生成源码里的括号 / of 必须跟着语言走 ===")
    st = style()
    # 列名用 ASCII：用户自己的中文列名**应该**出现在生成的源码里
    # （那是数据，不是界面文案），用中文列名测「零中文残留」会误报。
    df = pd.DataFrame({
        "group": ["A", "A", "B", "B"],
        "time": [0, 1, 0, 1],
        "value": [1.0, 2, 3, 4],
    })

    corr_spec = viz.ChartSpec(chart_type="heatmap", heat_kind="corr",
                               heat_cols=["value", "time"], title="T")
    zh_corr, _n = viz.generate_code("heatmap", df, corr_spec, style())
    corr_spec.lang = "en"
    en_corr, _n = viz.generate_code("heatmap", df, corr_spec, style())

    check("中文热图标题用全角括号", "（{m}）" in zh_corr, "中文排版就该用全角")
    check("英文热图标题不用全角括号",
          "（" not in en_corr and "）" not in en_corr,
          "英文界面导出的源码里混中文全角括号，像半成品")
    check("英文热图标题用半角括号", "({m})" in en_corr)

    pivot_spec = viz.ChartSpec(chart_type="heatmap", heat_kind="pivot",
                               x="time", y="value", group="group")
    zh_pivot, _n = viz.generate_code("heatmap", df, pivot_spec, style())
    pivot_spec.lang = "en"
    en_pivot, _n = viz.generate_code("heatmap", df, pivot_spec, style())

    check("中文热图色条不用英文 of", " of {y}" not in zh_pivot,
          "硬编码英文 of，中文界面里很突兀")
    check("英文热图色条用 of", "{agg} of {y}" in en_pivot)
    check("英文热图色条不用全角括号", "（" not in en_pivot)

    # 英文界面生成的源码里不该出现任何中文（列名本身是 ASCII）
    def has_cjk(t: str) -> bool:
        return any("一" <= ch <= "鿿" for ch in t)
    check("英文生成的源码零中文残留（相关热图）", not has_cjk(en_corr),
          "有中文残留")
    check("英文生成的源码零中文残留（分组热图）", not has_cjk(en_pivot),
          "有中文残留")


# --------------------------------------------------------------------- 语法守卫
def test_min_version_syntax():
    """
    源码必须能在**最低支持的 Python**（3.11）上解析。

    真实踩过的坑：`app/theme.py` 里写了
        f"    'figure.facecolor': {'\\'white\\'' if white else '\\'none\\''},\\n"
    —— f-string 的**表达式部分**里带反斜杠，要到 Python 3.12（PEP 701）才合法。
    开发机是 3.13，看不出来；但交付包**预置了 3.11 的锁和 cp311 wheel**，
    等于对外承诺支持 3.11 —— 结果用户装完依赖，一启动就是 SyntaxError。

    这里用 AST 扫，而不是靠「装一个 3.11 来编译」：
    - ast.parse(feature_version=(3,11)) **抓不到**这个坑（f-string 走另一套词法）
    - 但「f-string 的表达式部分里有没有反斜杠」是可以静态判断的
    - 而且这个守卫在任何 Python 上都能跑，不需要额外的解释器
    """
    print("\n=== 最低支持版本（3.11）的语法守卫 ===")
    import ast

    MIN_PY = (3, 11)
    files = [p for p in ROOT.rglob("*.py")
             if "vendor" not in p.parts and "__pycache__" not in p.parts
             and "dist" not in p.parts]
    check("扫到源码文件", len(files) > 5, f"{len(files)} 个")

    bad = []
    for f in files:
        try:
            src = f.read_text(encoding="utf-8")
        except Exception:
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError as exc:
            bad.append((f, f"解析失败：{exc}"))
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.JoinedStr):
                continue
            for part in node.values:
                if not isinstance(part, ast.FormattedValue):
                    continue
                seg = ast.get_source_segment(src, part.value) or ""
                if "\\" in seg:
                    rel = f.relative_to(ROOT)
                    bad.append((rel, f"L{part.lineno} f-string 表达式里有反斜杠：{seg[:60]}"))

    check(f"没有 f-string 表达式含反斜杠的写法（3.11 起不合法）",
          not bad, "；".join(f"{r}: {d}" for r, d in bad[:4]))

    # theme.py 这一处必须真的修好了（回归点）。
    # 注意别用「源码里有没有某段字符串」来判断 —— 注释里的反面示例也会被匹配上，
    # 那种断言会莫名其妙地红。直接从 AST 看 f-string 的表达式。
    import ast as _ast
    theme_src = (APP / "theme.py").read_text(encoding="utf-8")
    theme_tree = _ast.parse(theme_src)
    theme_bad: list[str] = []
    face_used = 0
    for node in _ast.walk(theme_tree):
        if not isinstance(node, _ast.JoinedStr):
            continue
        for part in node.values:
            if not isinstance(part, _ast.FormattedValue):
                continue
            seg = _ast.get_source_segment(theme_src, part.value) or ""
            if "\\" in seg:
                theme_bad.append(seg)
            if seg.strip() == "face":
                face_used += 1
    check("theme.py 的 f-string 表达式里没有反斜杠", not theme_bad, str(theme_bad[:2]))
    check("theme.py 的三处 facecolor 改用预先算好的 face 变量", face_used == 3,
          f"只找到 {face_used} 处")


# --------------------------------------------------------------------- 桌面快捷方式
def test_shortcut_double_click_is_not_silent():
    """
    桌面快捷方式双击之后，必须「有反应」。

    真实踩过的坑（2026-12-23，用户反馈「双击快捷方式打不开」）：
    1. already_running() 对 12 个端口逐个发 HTTP 探活。本机防火墙把连向
       **空端口**的 SYN 丢掉而不是回绝 → 每次都要等满 1.5 秒超时 =
       18.1 秒纯死等。而快捷方式走 pythonw.exe（**没有控制台**），
       这 18 秒屏幕上什么都不显示，用户只会以为「双击没反应」。
    2. 静默模式从头到尾一声不吭，没有任何一个可见界面。
    3. 交付包把预置依赖的字节码排掉了 → 用户首次启动要现编译
       pandas/numpy/matplotlib/pyarrow（实测十几秒），期间同样毫无反应。
    """
    print("\n=== 桌面快捷方式：双击必须有可见反馈，且不能白等 ===")
    import json
    import struct
    import threading
    import time
    import urllib.request
    import launcher

    # ---- 1) 端口探测必须瞬时 ----
    t0 = time.time()
    busy = launcher.port_busy(launcher.APP_PORT_PREFERRED + 5)   # 肯定没人用的端口
    dt = time.time() - t0
    check("port_busy 判定空端口为「不忙」", busy is False)
    check("port_busy 是瞬时的（< 0.5 秒）", dt < 0.5, f"用了 {dt:.2f}s")

    runner = launcher.AppRunner(preferred_port=8760)      # 一段没人用的端口
    t0 = time.time()
    found = runner.already_running()
    dt = time.time() - t0
    check("空端口区间扫描不误报", found is None, str(found))
    check("already_running 扫 12 个空端口很快（< 1.5 秒）", dt < 1.5, f"用了 {dt:.2f}s")

    # ---- 2) 静默模式必须有启动中页面 ----
    check("有启动中页面文件", launcher.BOOT_HTML.is_file(), str(launcher.BOOT_HTML))
    html = launcher.BOOT_HTML.read_text(encoding="utf-8")
    check("启动中页面有 .hide 样式（少了它，错误框和按钮会提前露出来）",
          ".hide{display:none" in html)
    check("启动中页面就绪后会自动跳到应用",
          "location.replace" in html or "location.href" in html)
    check("启动中页面的文案由 launcher 注入（不在 HTML 里写死）",
          launcher.BOOT_STRINGS_PLACEHOLDER in html)
    for key in launcher.BOOT_KEYS:
        check(f"i18n 有 {key}", key in i18n.STRINGS)
        check(f"{key} 中英文都有", bool(i18n.STRINGS.get(key)))

    # ---- 3) 启动中页面真能起来并正确响应 ----
    page = launcher.BootPage()
    url = page.start()
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            body = r.read().decode("utf-8")
        check("启动中页面返回 200 且有内容", len(body) > 500, f"{len(body)} 字节")
        check("页面里没有残留占位符", launcher.BOOT_STRINGS_PLACEHOLDER not in body)
        check("页面里已经注入了中文文案", "正在启动" in body)
        with urllib.request.urlopen(
                f"http://127.0.0.1:{page.port}/api/boot-state", timeout=10) as r:
            st = json.loads(r.read().decode("utf-8"))
        check("状态接口返回 phase=starting", st.get("phase") == "starting", str(st))

        page.set_running("http://127.0.0.1:8501")
        with urllib.request.urlopen(
                f"http://127.0.0.1:{page.port}/api/boot-state?ack=1", timeout=10) as r:
            st = json.loads(r.read().decode("utf-8"))
        check("就绪后状态变成 running", st.get("phase") == "running", str(st))
        check("就绪后带上应用地址", st.get("url") == "http://127.0.0.1:8501")
        check("页面确认收到后 launcher 知道可以收摊", page.acked is True)
    finally:
        page.shutdown()

    # ---- 4) 交付包必须带上预编译字节码 ----
    import importlib.util
    spec = importlib.util.spec_from_file_location("pack", str(ROOT / "打包.py"))
    pack = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pack)
    rules = pack.collect_rules()
    check("vendor 的字节码不会被排除掉",
          not pack.is_ignored(
              "vendor/site-packages/pandas/__pycache__/x.cpython-313.pyc", rules))
    check("依赖自带的 tests 目录仍然被排除",
          pack.is_ignored("vendor/site-packages/pandas/tests", rules))
    check("tests 目录里的字节码也仍然被排除",
          pack.is_ignored("vendor/site-packages/pandas/tests/__pycache__", rules))
    check("仓库自己的字节码仍然被排除",
          pack.is_ignored("app/__pycache__/i18n.cpython-313.pyc", rules))

    if not VENDOR.is_dir():
        print("       （没有 vendor/site-packages，跳过字节码一致性检查）")
        return
    tag = sys.implementation.cache_tag
    checked = mismatch = 0
    for py in VENDOR.rglob("*.py"):
        cache = py.parent / "__pycache__" / f"{py.stem}.{tag}.pyc"
        if not cache.is_file():
            continue
        checked += 1
        if checked > 200:
            break
        head = cache.read_bytes()[:16]
        mtime = struct.unpack("<I", head[8:12])[0]
        size = struct.unpack("<I", head[12:16])[0]
        st = py.stat()
        if mtime != int(st.st_mtime) or size != st.st_size:
            mismatch += 1
    check("预置依赖有字节码（首次启动不用现编译）", checked > 0, f"抽查到 {checked} 个")
    check("字节码与源文件对得上（mtime+size）", mismatch == 0,
          f"对不上 {mismatch}/{checked}")


def main() -> int:
    print(f"依赖来源：{VENDOR if VENDOR.is_dir() else '（开发环境）'}")
    test_h2_shutdown_clears_server()
    test_h3_title_and_labels()
    test_h4_backslash_escaping()
    test_m1_fill_group_mean()
    test_m2_x_candidates()
    test_m3_export_csv_no_index()
    test_m4_lock_file_exact()
    test_l2_upload_types()
    test_l3_log_path()
    test_l4_generated_code_localized()
    test_offline_availability_truthful()
    test_min_version_syntax()
    test_shortcut_double_click_is_not_silent()

    print("\n" + "=" * 60)
    if FAIL:
        print(f"失败 {len(FAIL)} 项（通过 {PASSES} 项）：")
        for f in FAIL:
            print(f"  - {f}")
        return 1
    print(f"回归测试全部通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
