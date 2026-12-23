# -*- coding: utf-8 -*-
"""
学术图表模板：折线图 / 柱状图 / 散点图 / 热图 / 箱线图。

核心设计 —— **「生成代码即真相」**：
    本模块不直接画图，而是生成一段**完整可独立运行**的 Python 源码，
    再执行这段源码拿到 figure。
    于是「导出的 PNG/SVG」和「导出的 .py」在数学上就是同一份代码，
    不会出现「图能看、代码却画不出来」的分裂。

生成物只依赖 matplotlib / numpy / pandas，不依赖本项目任何模块。
"""
from __future__ import annotations

import base64
import gzip
import io
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import i18n
from theme import rc_block

# --------------------------------------------------------------------- 规格
@dataclass
class ChartSpec:
    chart_type: str = "line"          # line | bar | scatter | heatmap | box
    x: str = ""
    y: str = ""
    ys: List[str] = field(default_factory=list)
    group: str = ""                   # 空字符串 = 不分组
    agg: str = "mean"                 # mean | median | sum | count
    error: str = "sd"                 # sd | sem | none
    heat_kind: str = "corr"           # corr | pivot
    heat_cols: List[str] = field(default_factory=list)
    corr_method: str = "pearson"      # pearson | spearman
    trend: bool = True
    jitter: bool = True
    notch: bool = False
    marker: str = "o"
    x_is_numeric: bool = True
    y_unit: str = ""
    title: str = ""
    x_label: str = ""
    y_label: str = ""
    figure_size: Tuple[float, float] = (7.09, 4.40)
    lang: str = "zh"                  # 生成的源码注释用哪种语言


# 导出文件名用 ASCII —— 中文文件名对国际用户不友好，也容易在别的系统上出问题
EXPORT_FILENAMES = {
    "line": "line_chart",
    "bar": "bar_chart",
    "scatter": "scatter_plot",
    "heatmap": "heatmap",
    "box": "box_plot",
}
DATA_CSV_NAME = "data.csv"


# --------------------------------------------------------------------- 公共片段
_HELPER_DOC_ZH = "按 x 聚合并算出均值/中位数与误差棒。返回 (x, value, err)。"
_HELPER_DOC_EN = ("Aggregate by x and compute the mean/median plus the error bars. "
                  "Returns (x, value, err).")


def _helpers(lang: str = "zh") -> str:
    """
    生成代码里的公共函数片段。

    注释语言跟着界面语言走 —— 英文用户导出的 .py 里不应该出现中文注释，
    否则脚本虽然能跑，读起来却像半成品。
    """
    doc = _HELPER_DOC_ZH if lang == "zh" else _HELPER_DOC_EN
    return f'''
def _agg(frame, x, y, agg, error):
    """{doc}"""
    g = frame.groupby(x, dropna=True, sort=False)[y]
    value = g.agg(agg)
    count = g.count()
    if error == "sd":
        err = g.std(ddof=1)
    elif error == "sem":
        err = g.std(ddof=1) / np.sqrt(count.replace(0, np.nan))
    else:
        err = pd.Series(np.nan, index=value.index)
    return value.index.to_numpy(), value.to_numpy(dtype=float), err.to_numpy(dtype=float)


def _is_num(series):
    return pd.api.types.is_numeric_dtype(series)
'''


_MARKERS = "['o', 's', '^', 'D', 'v', 'P', 'X', '*', '<', '>']"


def _py_header(title: str, desc: str, req_cols: List[str], source_hint: str,
               lang: str = "zh") -> str:
    cols = "、".join(repr(c) for c in req_cols)
    joiner = "、" if lang == "zh" else ", "
    cols = joiner.join(repr(c) for c in req_cols)
    return (
        "# -*- coding: utf-8 -*-\n"
        f'"""\n{title}\n\n{desc}\n\n'
        f"{i18n.tr('gen_needs_cols', lang, cols=cols)}\n"
        f"{i18n.tr('gen_source_of', lang, src=source_hint)}\n"
        '"""\n'
        "import matplotlib.pyplot as plt\n"
        "import numpy as np\n"
        "import pandas as pd\n"
        "\n"
    )


def _wrap_b64(blob: str, width: int = 120) -> str:
    """把 base64 折成多行，免得生成的源码出现一条几千字符的长行。"""
    return "".join(f'    "{blob[i:i + width]}"\n' for i in range(0, len(blob), width))


def _data_block(df: pd.DataFrame, cols: List[str], lang: str = "zh") -> Tuple[str, str]:
    """
    生成「数据准备」代码块。

    **数据永远内嵌在脚本里**，脚本因此是自包含的：
    - 独立运行 → 直接能跑，不用管旁边还有什么文件
    - 被 App 内 exec → 也有数据可用

    实测踩过：早先的写法是「数据量大就另存成同目录的 data.csv，脚本去读它」。
    这在 App 里是**行不通**的 —— App 是在内存里出图，那个 CSV 根本不存在，
    于是数据一多（>1500 行或 >300KB）整个出图流程直接 FileNotFoundError。
    用小样本根本碰不到这个坑。

    两种内嵌方式：
    - 小的 → 直接写成 CSV 字符串（用户打开脚本就能看见自己的数据）
    - 大的 → gzip 压缩后再 base64（体积约为原 CSV 的 1/4 ~ 1/10）
    """
    keep = [c for c in cols if c in df.columns]
    sub = df[keep].copy()
    csv = sub.to_csv(index=False)
    note = i18n.tr("gen_embedded", lang)

    if len(sub) <= 1500 and len(csv) <= 300_000 and '"""' not in csv:
        # **反斜杠必须转义**。
        # CSV 文本直接塞进 Python 三引号字符串时，\u \n \t \r 都会被当成转义序列：
        #   数据里有 "C:\users"  → 生成的源码直接 SyntaxError
        #                              （'unicodeescape' codec can't decode bytes...
        #                                truncated \uXXXX escape）
        #   数据里有 "C:\new"    → \n 变成真换行，数据被悄悄改坏
        # 先把每个反斜杠写成两个，Python 解析出来才是原样的一个。
        safe = csv.replace("\\", "\\\\")
        # 收尾的 """ 前面必须隔着换行：万一最后一行以 " 结尾，
        # 紧挨着 """ 会被当成字符串结束，后面多出来的引号就是语法错误。
        if not safe.endswith("\n"):
            safe += "\n"
        block = (
            "from io import StringIO\n"
            "\n"
            "DATA_CSV = \"\"\"\n"
            f"{safe}"
            "\"\"\"\n"
            "df = pd.read_csv(StringIO(DATA_CSV))\n"
        )
        return block, note

    # 大数据：gzip 压缩 + base64，仍然自包含
    blob = base64.b64encode(gzip.compress(csv.encode("utf-8"), 6)).decode("ascii")
    block = (
        "import base64\n"
        "import gzip\n"
        "from io import StringIO\n"
        "\n"
        "DATA_CSV_B64 = (\n"
        + _wrap_b64(blob) +
        ")\n"
        "\n"
        "df = pd.read_csv(StringIO(gzip.decompress("
        "base64.b64decode(DATA_CSV_B64)).decode('utf-8')))\n"
    )
    return block, note


def _footer(name: str, lang: str = "zh") -> str:
    # 保存与显示必须放在 __main__ 守卫里：
    #  - 独立运行时（__main__）→ 存图 + 弹窗给用户看
    #  - 被 App 内 exec 时（__name__ 另有取值）→ 只建图，不存不弹
    #    否则 plt.show() 在有 GUI 后端时会**阻塞**整个流程。
    #
    # 输出目录取「脚本自己所在目录」，而不是当前工作目录：
    # 用户从别的目录执行 `python D:\某处\line_chart.py` 时，
    # 图应该落在脚本旁边，而不是落在他当时所在的目录里。
    out = (
        "\n"
        f"# ===================== {i18n.tr('gen_export_section', lang)} =====================\n"
        "if __name__ == '__main__':\n"
        "    import os\n"
        "    _HERE = (os.path.dirname(os.path.abspath(__file__))\n"
        "             if '__file__' in globals() else os.getcwd())\n"
        f"    fig.savefig(os.path.join(_HERE, '{name}.png'), dpi=300, bbox_inches='tight')\n"
        f"    fig.savefig(os.path.join(_HERE, '{name}.svg'), bbox_inches='tight')\n"
        "    plt.show()\n"
    )
    return out


# --------------------------------------------------------------------- 各图代码
def _code_line(df: pd.DataFrame, spec: ChartSpec, style: dict) -> Tuple[str, str]:
    lang = spec.lang
    cols = [spec.x] + list(spec.ys) + ([spec.group] if spec.group else [])
    block, note = _data_block(df, cols, lang)
    colors = style["palette_colors"]
    w, h = spec.figure_size
    ys = spec.ys or ([spec.y] if spec.y else [])
    body = f'''
X = {spec.x!r}
YS = {ys!r}
GROUP = {spec.group!r}
AGG = {spec.agg!r}
ERROR = {spec.error!r}
COLORS = {colors!r}
MARKERS = {_MARKERS}

fig, ax = plt.subplots(figsize=({w}, {h}))
groups = list(pd.unique(df[GROUP].dropna())) if GROUP and GROUP in df.columns else [None]
for gi, grp in enumerate(groups):
    sub = df if grp is None else df[df[GROUP] == grp]
    for yi, ycol in enumerate(YS):
        if ycol not in sub.columns:
            continue
        xs, ys_, err = _agg(sub, X, ycol, AGG, ERROR)
        if _is_num(sub[X]):
            order = np.argsort(np.asarray(xs, dtype=float))
            xs = np.asarray(xs)[order]
            ys_ = np.asarray(ys_)[order]
            err = np.asarray(err)[order]
        else:
            xs = np.asarray(xs)
        color = COLORS[gi % len(COLORS)]
        ls = "-" if len(YS) == 1 else ["-", "--", "-.", ":"][yi % 4]
        mk = MARKERS[yi % len(MARKERS)] if len(YS) > 1 else MARKERS[0]
        ax.plot(xs, ys_, linestyle=ls, marker=mk, color=color,
                label=(f"{{grp}} · {{ycol}}" if grp is not None else ycol),
                markerfacecolor="white", markeredgewidth=0.9)
        if ERROR != "none" and np.isfinite(err).any():
            ax.errorbar(xs, ys_, yerr=err, fmt="none", ecolor=color,
                        elinewidth=0.8, capsize=2.5, alpha=0.8)

if GROUP and GROUP in df.columns:
    seen, handles, labels = set(), [], []
    for h, l in zip(*ax.get_legend_handles_labels()):
        if l in seen:
            continue
        seen.add(l)
        handles.append(h)
        labels.append(l)
    ax.legend(handles, labels, loc="best", ncol=1)
else:
    ax.legend(loc="best")

ax.set_xlabel({spec.x_label or spec.x!r})
ax.set_ylabel({spec.y_label or (spec.y if spec.y else (ys[0] if ys else ""))!r})
if {spec.title!r}:
    ax.set_title({spec.title!r})
'''
    title = i18n.tr("gen_chart_line", lang)
    code = (_py_header(title, i18n.tr("gen_header", lang, chart=title),
                       cols, note, lang)
            + rc_block(style) + _helpers(lang) + block + body
            + _footer(EXPORT_FILENAMES["line"], lang))
    return code, note


def _code_bar(df: pd.DataFrame, spec: ChartSpec, style: dict) -> Tuple[str, str]:
    lang = spec.lang
    cols = [spec.x] + list(spec.ys) + ([spec.group] if spec.group else [])
    block, note = _data_block(df, cols, lang)
    colors = style["palette_colors"]
    w, h = spec.figure_size
    ys = spec.ys or ([spec.y] if spec.y else [])
    body = f'''
X = {spec.x!r}
YS = {ys!r}
GROUP = {spec.group!r}
AGG = {spec.agg!r}
ERROR = {spec.error!r}
COLORS = {colors!r}

fig, ax = plt.subplots(figsize=({w}, {h}))

if GROUP and GROUP in df.columns:
    groups = list(pd.unique(df[GROUP].dropna()))
    xs_all = list(pd.unique(df[X].dropna()))
    n = max(len(groups), 1)
    width = 0.8 / n
    for gi, grp in enumerate(groups):
        sub = df[df[GROUP] == grp]
        positions, values, errors = [], [], []
        for xv in xs_all:
            vals = sub.loc[sub[X] == xv, YS[0]].dropna() if YS[0] in sub.columns else pd.Series(dtype=float)
            if len(vals) == 0:
                values.append(np.nan); errors.append(np.nan); positions.append(xv); continue
            v = vals.agg(AGG) if hasattr(vals, "agg") else float(vals)
            if ERROR == "sd":
                e = float(vals.std(ddof=1)) if len(vals) > 1 else 0.0
            elif ERROR == "sem":
                e = float(vals.std(ddof=1) / np.sqrt(len(vals))) if len(vals) > 1 else 0.0
            else:
                e = 0.0
            values.append(v); errors.append(e); positions.append(xv)
        idx = np.arange(len(xs_all)) + (gi - (n - 1) / 2) * width
        ax.bar(idx, values, width=width * 0.92, color=COLORS[gi % len(COLORS)],
               label=str(grp), edgecolor="white", linewidth=0.6)
        if ERROR != "none":
            ax.errorbar(idx, values, yerr=errors, fmt="none", ecolor="#333333",
                        elinewidth=0.8, capsize=2.5, alpha=0.85)
    ax.set_xticks(np.arange(len(xs_all)))
    ax.set_xticklabels([str(v) for v in xs_all])
    ax.legend(loc="best")
else:
    xs_, ys_, err = _agg(df, X, YS[0], AGG, ERROR)
    if _is_num(df[X]):
        o = np.argsort(np.asarray(xs_, dtype=float)); xs_ = np.asarray(xs_)[o]; ys_ = np.asarray(ys_)[o]; err = np.asarray(err)[o]
    ax.bar([str(v) for v in xs_], ys_, color=COLORS[0], edgecolor="white", linewidth=0.6)
    if ERROR != "none":
        ax.errorbar(range(len(xs_)), ys_, yerr=err, fmt="none", ecolor="#333333",
                    elinewidth=0.8, capsize=2.5, alpha=0.85)

ax.set_xlabel({spec.x_label or spec.x!r})
ax.set_ylabel({spec.y_label or (spec.y if spec.y else (ys[0] if ys else ""))!r})
if {spec.title!r}:
    ax.set_title({spec.title!r})
'''
    title = i18n.tr("gen_chart_bar", lang)
    code = (_py_header(title, i18n.tr("gen_header", lang, chart=title),
                       cols, note, lang)
            + rc_block(style) + _helpers(lang) + block + body
            + _footer(EXPORT_FILENAMES["bar"], lang))
    return code, note


def _code_scatter(df: pd.DataFrame, spec: ChartSpec, style: dict) -> Tuple[str, str]:
    lang = spec.lang
    cols = [spec.x, spec.y] + ([spec.group] if spec.group else [])
    block, note = _data_block(df, cols, lang)
    colors = style["palette_colors"]
    w, h = spec.figure_size
    body = f'''
X = {spec.x!r}
Y = {spec.y!r}
GROUP = {spec.group!r}
COLORS = {colors!r}
MARKERS = {_MARKERS}
TREND = {bool(spec.trend)!r}

fig, ax = plt.subplots(figsize=({w}, {h}))
groups = list(pd.unique(df[GROUP].dropna())) if GROUP and GROUP in df.columns else [None]

for gi, grp in enumerate(groups):
    sub = df if grp is None else df[df[GROUP] == grp]
    sub = sub.dropna(subset=[X, Y])
    if len(sub) == 0:
        continue
    color = COLORS[gi % len(COLORS)]
    ax.scatter(sub[X], sub[Y], s=28, color=color, alpha=0.75,
               edgecolor="white", linewidth=0.4,
               marker=MARKERS[gi % len(MARKERS)],
               label=(str(grp) if grp is not None else Y))
    if TREND and len(sub) >= 3:
        xv = sub[X].to_numpy(dtype=float)
        yv = sub[Y].to_numpy(dtype=float)
        if np.isfinite(xv).all() and np.ptp(xv) > 0:
            slope, intercept = np.polyfit(xv, yv, 1)
            xs = np.linspace(xv.min(), xv.max(), 100)
            ys = slope * xs + intercept
            pred = slope * xv + intercept
            ss_res = float(((yv - pred) ** 2).sum())
            ss_tot = float(((yv - yv.mean()) ** 2).sum())
            r2 = 1 - ss_res / ss_tot if ss_tot > 0 else float("nan")
            ax.plot(xs, ys, color=color, linestyle="--", linewidth=1.1, alpha=0.9)
            ax.annotate(f"$R^2$ = {{r2:.3f}}", xy=(0.03, 0.94 - 0.09 * gi),
                        xycoords="axes fraction", fontsize=8, color=color)

if GROUP and GROUP in df.columns:
    ax.legend(loc="best")
ax.set_xlabel({spec.x_label or spec.x!r})
ax.set_ylabel({spec.y_label or spec.y!r})
if {spec.title!r}:
    ax.set_title({spec.title!r})
'''
    title = i18n.tr("gen_chart_scatter", lang)
    code = (_py_header(title, i18n.tr("gen_header", lang, chart=title),
                       cols, note, lang)
            + rc_block(style) + _helpers(lang) + block + body
            + _footer(EXPORT_FILENAMES["scatter"], lang))
    return code, note


def _code_heatmap(df: pd.DataFrame, spec: ChartSpec, style: dict) -> Tuple[str, str]:
    if spec.heat_kind == "corr":
        lang = spec.lang
        cols = spec.heat_cols or []
        block, note = _data_block(df, cols, lang)
        w, h = spec.figure_size
        err_corr = i18n.tr("gen_err_corr_cols", lang)
        corr_label = i18n.tr("gen_corr_label", lang)
        # 括号跟着界面语言走：中文全角，英文半角。
        # 之前这里写死 f"（{{METHOD}}）"，英文界面导出的源码里也带中文全角括号。
        suffix_tpl = i18n.tr("gen_corr_suffix", lang, m="{m}")
        body = f'''
COLS = {cols!r}
METHOD = {spec.corr_method!r}
_CORR_SUFFIX = {suffix_tpl!r}

use = [c for c in COLS if c in df.columns and pd.api.types.is_numeric_dtype(df[c])]
if len(use) < 2:
    raise ValueError({err_corr!r})
corr = df[use].corr(method=METHOD)

fig, ax = plt.subplots(figsize=({w}, {h}))
im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
ax.set_xticks(range(len(use)))
ax.set_yticks(range(len(use)))
ax.set_xticklabels(use, rotation=45, ha="right")
ax.set_yticklabels(use)
for i in range(len(use)):
    for j in range(len(use)):
        v = corr.values[i, j]
        ax.text(j, i, f"{{v:.2f}}", ha="center", va="center", fontsize=7,
                color="white" if abs(v) > 0.55 else "#222222")
cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
cbar.set_label({corr_label!r})
if {spec.title!r}:
    ax.set_title({spec.title!r} + _CORR_SUFFIX.format(m=METHOD.capitalize()))
'''
    else:
        lang = spec.lang
        cols = [spec.x, spec.y] + ([spec.group] if spec.group else [])
        block, note = _data_block(df, cols, lang)
        w, h = spec.figure_size
        err_pivot = i18n.tr("gen_err_pivot_group", lang)
        # colorbar 标题不能写死英文 "of"：中文界面导出的是英文标签，
        # 英文界面导出时括号也该是半角。模板和聚合方式的名字都跟着语言走。
        cbar_tpl = i18n.tr("gen_pivot_cbar", lang, agg="{agg}", y="{y}")
        agg_text = {aid: i18n.label_of(i18n.AGG_LABELS[aid], lang)
                    for aid in i18n.AGG_LABELS}
        body = f'''
X = {spec.x!r}
Y = {spec.y!r}
GROUP = {spec.group!r}
AGG = {spec.agg!r}
_CBAR_TPL = {cbar_tpl!r}
_AGG_TEXT = {agg_text!r}

if not GROUP or GROUP not in df.columns:
    raise ValueError({err_pivot!r})
pivot = df.pivot_table(index=GROUP, columns=X, values=Y, aggfunc=AGG)
pivot = pivot.reindex(sorted(pivot.index))

fig, ax = plt.subplots(figsize=({w}, {h}))
im = ax.imshow(pivot.values, cmap="YlGnBu", aspect="auto")
ax.set_xticks(range(pivot.shape[1]))
ax.set_xticklabels([str(c) for c in pivot.columns], rotation=45, ha="right")
ax.set_yticks(range(pivot.shape[0]))
ax.set_yticklabels([str(i) for i in pivot.index])
for i in range(pivot.shape[0]):
    for j in range(pivot.shape[1]):
        v = pivot.values[i, j]
        if np.isfinite(v):
            ax.text(j, i, f"{{v:.3g}}", ha="center", va="center", fontsize=7)
cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
cbar.set_label(_CBAR_TPL.format(agg=_AGG_TEXT.get(AGG, AGG), y=Y))
if {spec.title!r}:
    ax.set_title({spec.title!r})
'''
    title = i18n.tr("gen_chart_heatmap", lang)
    code = (_py_header(title, i18n.tr("gen_header", lang, chart=title),
                       spec.heat_cols or [spec.x, spec.y], note, lang)
            + rc_block(style) + _helpers(lang) + block + body
            + _footer(EXPORT_FILENAMES["heatmap"], lang))
    return code, note


def _code_box(df: pd.DataFrame, spec: ChartSpec, style: dict) -> Tuple[str, str]:
    lang = spec.lang
    cols = [spec.y] + ([spec.group] if spec.group else [])
    block, note = _data_block(df, cols, lang)
    colors = style["palette_colors"]
    w, h = spec.figure_size
    body = f'''
Y = {spec.y!r}
GROUP = {spec.group!r}
COLORS = {colors!r}
JITTER = {bool(spec.jitter)!r}
NOTCH = {bool(spec.notch)!r}
RNG = np.random.default_rng(20240101)

fig, ax = plt.subplots(figsize=({w}, {h}))
sub = df.dropna(subset=[Y])
if GROUP and GROUP in df.columns:
    levels = list(pd.unique(sub[GROUP].dropna()))
    data = [sub.loc[sub[GROUP] == lv, Y].to_numpy(dtype=float) for lv in levels]
    data = [d for d in data if len(d) > 0]
    levels = [lv for lv, d in zip(levels, data) if len(d) > 0]
else:
    levels = [Y]
    data = [sub[Y].to_numpy(dtype=float)]

bp_kwargs = dict(patch_artist=True, notch=NOTCH, widths=0.55,
                  medianprops=dict(color="#222222", linewidth=1.2),
                  whiskerprops=dict(color="#444444", linewidth=1.0),
                  capprops=dict(color="#444444", linewidth=1.0),
                  flierprops=dict(marker="o", markersize=3, markerfacecolor="none",
                                  markeredgecolor="#888888", linestyle="none"))
tick_names = [str(lv) for lv in levels]
try:
    # matplotlib 3.9 renamed this argument to tick_labels; 3.11 removed labels
    bp = ax.boxplot(data, tick_labels=tick_names, **bp_kwargs)
except TypeError:
    bp = ax.boxplot(data, labels=tick_names, **bp_kwargs)
for i, patch in enumerate(bp["boxes"]):
    patch.set_facecolor(COLORS[i % len(COLORS)])
    patch.set_alpha(0.72)
    patch.set_edgecolor(COLORS[i % len(COLORS)])
    patch.set_linewidth(1.1)

if JITTER:
    for i, d in enumerate(data):
        if len(d) == 0:
            continue
        x = np.full(len(d), i + 1, dtype=float) + RNG.normal(0, 0.055, len(d))
        ax.scatter(x, d, s=9, color="#333333", alpha=0.45, zorder=3, linewidths=0)

ax.set_ylabel({spec.y_label or spec.y!r})
if GROUP and GROUP in df.columns:
    ax.set_xlabel({spec.x_label or spec.group!r})
if {spec.title!r}:
    ax.set_title({spec.title!r})
'''
    title = i18n.tr("gen_chart_box", lang)
    code = (_py_header(title, i18n.tr("gen_header", lang, chart=title),
                       cols, note, lang)
            + rc_block(style) + _helpers(lang) + block + body
            + _footer(EXPORT_FILENAMES["box"], lang))
    return code, note


_GENERATORS = {
    "line": _code_line,
    "bar": _code_bar,
    "scatter": _code_scatter,
    "heatmap": _code_heatmap,
    "box": _code_box,
}


# --------------------------------------------------------------------- 对外接口
def generate_code(chart_type: str, df: pd.DataFrame, spec: ChartSpec, style: dict) -> Tuple[str, str]:
    fn = _GENERATORS.get(chart_type)
    if fn is None:
        raise ValueError(i18n.tr("err_unknown_chart", spec.lang, v=chart_type))
    return fn(df, spec, style)


def render(chart_type: str, df: pd.DataFrame, spec: ChartSpec, style: dict):
    """
    生成并执行源码，返回 (figure, 源码文本)。
    图和代码来自同一段源码，所以永远一致。
    """
    code, _note = generate_code(chart_type, df, spec, style)
    namespace = {"__name__": "expviz_generated"}
    exec(compile(code, "<expviz-generated>", "exec"), namespace)  # noqa: S102
    fig = namespace.get("fig")
    if fig is None:
        raise RuntimeError(i18n.tr("err_no_figure", spec.lang))
    return fig, code


# --------------------------------------------------------------------- 导出
def fig_to_bytes(fig, fmt: str = "png", dpi: int = 300, transparent: bool = False) -> bytes:
    buf = io.BytesIO()
    kwargs = {"format": fmt, "bbox_inches": "tight"}
    if fmt.lower() == "png":
        kwargs["dpi"] = int(dpi)
    if transparent:
        kwargs["transparent"] = True
    fig.savefig(buf, **kwargs)
    buf.seek(0)
    return buf.getvalue()


def export_data_csv(df: pd.DataFrame, spec: ChartSpec) -> bytes:
    cols = [spec.x, spec.y] + list(spec.ys) + ([spec.group] if spec.group else []) \
        + list(spec.heat_cols)
    keep = [c for c in dict.fromkeys(cols) if c in df.columns]
    if not keep:
        keep = list(df.columns)
    # index=False：和 _data_block() 内嵌进生成源码的数据保持一致。
    # 之前用 index=True，导出的 data.csv 会多出一列没有表头的匿名索引，
    # 用户在 Excel 里打开会看到一个空列，而且和脚本里实际读到的数据对不上。
    return df[keep].to_csv(index=False).encode("utf-8-sig")


def spec_summary(spec: ChartSpec, lang: str = "zh") -> str:
    """给用户看的「这张图是怎么来的」，避免改参数时不知道改了什么。"""
    parts = [i18n.tr("sum_chart_type", lang,
                      v=i18n.label_of(i18n.CHART_LABELS.get(spec.chart_type,
                                                           ("", spec.chart_type)), lang))]
    if spec.chart_type == "heatmap":
        if spec.heat_kind == "corr":
            method = i18n.tr("corr_pearson_short" if spec.corr_method == "pearson"
                             else "corr_spearman_short", lang)
            parts.append(i18n.tr("sum_corr", lang, method=method,
                                  cols="、".join(spec.heat_cols)))
        else:
            parts.append(i18n.tr(
                "sum_pivot", lang, row=spec.group, col=spec.x, val=spec.y,
                agg=i18n.label_of(i18n.AGG_LABELS.get(spec.agg, ("", spec.agg)), lang)))
        return "；".join(parts)
    if spec.chart_type == "scatter":
        parts.append(i18n.tr("sum_xy", lang, x=spec.x, y=spec.y))
    elif spec.chart_type == "box":
        parts.append(i18n.tr("sum_y", lang, y=spec.y))
        if spec.group:
            parts.append(i18n.tr("sum_group", lang, g=spec.group))
    else:
        parts.append(i18n.tr("sum_xy", lang, x=spec.x,
                              y="、".join(spec.ys) or spec.y))
        if spec.group:
            parts.append(i18n.tr("sum_group", lang, g=spec.group))
        parts.append(i18n.tr(
            "sum_agg", lang,
            agg=i18n.label_of(i18n.AGG_LABELS.get(spec.agg, ("", spec.agg)), lang),
            err=i18n.label_of(i18n.ERROR_LABELS.get(spec.error, ("", spec.error)), lang)))
    return "；".join(parts)
