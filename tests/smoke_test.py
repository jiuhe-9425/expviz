# -*- coding: utf-8 -*-
"""
冒烟测试：不依赖 Streamlit，直接验证「读数据 → 清洗 → 识别 → 出图 → 导出」全链路。

刻意断言**产物**（PNG 字节数、SVG 是否含中文文本、生成的源码能否独立运行），
而不是断言函数返回值 —— 后者绿了不代表用户看到的那一屏是对的。
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))

# 优先用**交付用的依赖**（vendor/site-packages），而不是开发机环境里装的那些。
# 否则会出现「开发机能跑、目标机上炸」——
# 真例：matplotlib 3.11 移除了 boxplot 的 labels 参数，
# 开发机是 3.10（照常工作），交付包是 3.11（直接 TypeError）。
VENDOR = Path(__file__).resolve().parent.parent / "vendor" / "site-packages"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))

import numpy as np
import pandas as pd

import dataio
import theme
import viz

print(f"依赖来源：{VENDOR if VENDOR.is_dir() else '（开发环境）'}")
try:
    import matplotlib
    print(f"matplotlib 版本：{matplotlib.__version__}")
except Exception:
    pass

FAIL = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name} {detail}")
        FAIL.append(name)


def make_data() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    rows = []
    groups = ["对照组", "低剂量组", "高剂量组"]
    for g in groups:
        base = {"对照组": 10.0, "低剂量组": 18.0, "高剂量组": 27.0}[g]
        for rep in range(1, 9):
            for t in [0, 2, 4, 6, 8]:
                rows.append({
                    "分组": g,
                    "重复": rep,
                    "时间(h)": t,
                    "存活率(%)": round(base + 0.9 * t + rng.normal(0, 1.6), 2),
                    "细胞密度": int(base * 120 + rng.normal(0, 40)),
                })
    return pd.DataFrame(rows)


def main() -> int:
    print("\n=== 1. 读取 / 清洗 / 识别 ===")
    raw = make_data()
    buf = io.BytesIO(raw.to_csv(index=False).encode("utf-8"))
    res = dataio.read_upload("实验数据.csv", buf.getvalue())
    check("CSV 读取成功", res.df.shape == raw.shape, str(res.df.shape))

    cleaned, rep = dataio.clean_table(res.df, missing_strategy="keep")
    roles = dataio.detect_roles(cleaned)
    check("识别出数值列", "存活率(%)" in roles.numeric, str(roles.numeric))
    check("带单位的列被转成数值", pd.api.types.is_numeric_dtype(cleaned["存活率(%)"]))
    check("单位被记录", rep.unit_found.get("存活率(%)") == "%", str(rep.unit_found))
    check("识别出分组列", "分组" in roles.group_candidates, str(roles.group_candidates))
    check("数值列作为 y 候选", "细胞密度" in roles.y_candidates, str(roles.y_candidates))

    # 缺列名 / 重复行 / 缺失值 的清洗
    messy = raw.copy()
    messy.columns = [" 分组 ", "重复", "时间(h)", "存活率(%)", "细胞密度"]
    messy.loc[0, "细胞密度"] = np.nan          # 先制造缺失，再复制整行
    messy = pd.concat([messy, messy.head(3)], ignore_index=True)
    c2, r2 = dataio.clean_table(messy)
    check("列名空白被清理", "分组" in c2.columns, str(list(c2.columns)))
    check("重复行被删除", r2.dropped_duplicates == 3, str(r2.dropped_duplicates))
    check("缺失值被统计", r2.missing_before.get("细胞密度", 0) >= 1, str(r2.missing_before))

    # GBK 编码的 CSV 也要能读
    gbk_bytes = raw.to_csv(index=False).encode("gb18030")
    res_gbk = dataio.read_upload("gbk.csv", gbk_bytes)
    check("GBK 编码 CSV 中文不乱码", "对照组" in set(res_gbk.df["分组"]))

    print("\n=== 2. 风格解析 ===")
    cfg = theme.StyleConfig()
    st = theme.apply_style(cfg)
    check("解析到西文字体", bool(st["latin_font"]), st["latin_font"])
    check("解析到中文字体", bool(st["cjk_font"]), str(st["cjk_font"]))
    check("配色非空", len(st["palette_colors"]) >= 6)
    check("负号不乱码", theme.plt.rcParams["axes.unicode_minus"] is False)
    check("rc_block 能接上这份 style", "Microsoft YaHei" in theme.rc_block(st),
          "中文字体没进 rcParams → 图上会是方框")

    print("\n=== 3. 五种图表 + 导出 ===")
    df = cleaned
    specs = {
        "line": viz.ChartSpec(chart_type="line", x="时间(h)", ys=["存活率(%)"], group="分组"),
        "bar": viz.ChartSpec(chart_type="bar", x="时间(h)", ys=["存活率(%)"], group="分组"),
        "scatter": viz.ChartSpec(chart_type="scatter", x="时间(h)", y="存活率(%)", group="分组"),
        "heatmap": viz.ChartSpec(chart_type="heatmap", heat_kind="corr",
                                 heat_cols=["存活率(%)", "细胞密度"]),
        "box": viz.ChartSpec(chart_type="box", y="存活率(%)", group="分组"),
    }
    outdir = Path(tempfile.mkdtemp(prefix="expviz_smoke_"))
    for ctype, sp in specs.items():
        sp.figure_size = (7.09, 4.40)
        try:
            fig, code = viz.render(ctype, df, sp, st)
        except Exception as exc:
            check(f"{ctype} 出图", False, f"{type(exc).__name__}: {exc}")
            continue
        check(f"{ctype} 出图", fig is not None)

        png = viz.fig_to_bytes(fig, "png", dpi=300)
        svg = viz.fig_to_bytes(fig, "svg")
        check(f"{ctype} PNG 非空", len(png) > 5000, f"{len(png)} bytes")
        check(f"{ctype} SVG 为矢量", b"<svg" in svg[:2000] and len(svg) > 2000, f"{len(svg)} bytes")

        # 生成的源码必须能独立运行（写到临时目录，用子进程真跑）
        pyfile = outdir / f"{ctype}.py"
        pyfile.write_text(code, encoding="utf-8")
        run_env = os.environ.copy()
        run_env["MPLBACKEND"] = "Agg"          # 无窗口后端，避免 plt.show() 阻塞子进程
        run_env["PYTHONIOENCODING"] = "utf-8"
        r = subprocess.run([sys.executable, str(pyfile)], capture_output=True,
                           cwd=str(outdir), timeout=180, env=run_env)
        check(f"{ctype} 生成的源码可独立运行", r.returncode == 0,
              r.stderr.decode("utf-8", "ignore")[-400:])

        (outdir / f"{ctype}.png").write_bytes(png)
        (outdir / f"{ctype}.svg").write_bytes(svg)

    print("\n=== 4. 分组均值热图 ===")
    sp = viz.ChartSpec(chart_type="heatmap", heat_kind="pivot", x="时间(h)",
                        y="存活率(%)", group="分组")
    try:
        fig, code = viz.render("heatmap", df, sp, st)
        check("分组均值热图出图", fig is not None)
        check("热图 PNG 非空", len(viz.fig_to_bytes(fig, "png")) > 5000)
    except Exception as exc:
        check("分组均值热图出图", False, f"{type(exc).__name__}: {exc}")

    print("\n=== 5. 中文渲染检查（SVG 里应能读到中文字符）===")
    sp = viz.ChartSpec(chart_type="box", y="存活率(%)", group="分组")
    fig, _ = viz.render("box", df, sp, st)
    svg = viz.fig_to_bytes(fig, "svg").decode("utf-8", "ignore")
    check("SVG 含中文分组名", "对照组" in svg, "可能是 svg.fonttype=path 导致文字转路径")

    print("\n=== 6. 大数据量（走「gzip+base64 内嵌」分支）===")
    # 实测踩过：数据超过 1500 行时，生成的源码会走「另存 data.csv」分支，
    # 那段代码里原本直接写 os.path.abspath(__file__)，
    # 而 App 内 exec 这段源码时命名空间里没有 __file__ → NameError，
    # 整个出图流程直接崩。开发时用小样本根本碰不到。
    try:
        big = make_data()
        big = pd.concat([big] * 30, ignore_index=True)   # > 1500 行
        sp_big = viz.ChartSpec(chart_type="line", x="时间(h)",
                                ys=["存活率(%)"], group="分组")
        fig_big, code_big = viz.render("line", big, sp_big, st)
        check("大数据量出图成功", fig_big is not None)
        check("大数据量走的是「gzip+base64 内嵌」分支",
              "DATA_CSV_B64" in code_big and "gzip.decompress" in code_big)
        check("大数据量源码不依赖外部文件",
              "read_csv('data.csv')" not in code_big
              and "os.path.join(HERE" not in code_big)
    except Exception as exc:
        check("大数据量出图成功", False, f"{type(exc).__name__}: {exc}")

    print("\n=== 7. 生成的源码独立运行时把图存在脚本旁边 ===")
    try:
        spec_run = viz.ChartSpec(chart_type="line", x="时间(h)",
                                 ys=["存活率(%)"], group="分组")
        code_run, _ = viz.generate_code("line", df, spec_run, st)
        script = outdir / "standalone_check.py"
        script.write_text(code_run, encoding="utf-8")
        r = subprocess.run([sys.executable, str(script)], cwd=str(outdir),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=180)
        check("独立脚本跑通", r.returncode == 0, (r.stderr or "")[-300:])
        check("图落在脚本旁边（不是当前工作目录）",
              (outdir / "line_chart.png").exists())
    except Exception as exc:
        check("独立脚本跑通", False, f"{type(exc).__name__}: {exc}")

    print(f"\n产物目录：{outdir}")
    print("\n" + ("=" * 60))
    if FAIL:
        print(f"失败 {len(FAIL)} 项：")
        for f in FAIL:
            print(f"  - {f}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
