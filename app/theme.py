# -*- coding: utf-8 -*-
"""
顶刊风格绘图预设：字体 / 字号 / 配色 / 坐标轴格式。

设计约束：
1. 所有参数必须可序列化，并能**内联进自动生成的 Python 源码**里，
   使生成的 .py 文件脱离本项目也能独立运行（只依赖 matplotlib / numpy / pandas）。
2. 不写死字体名：按「优先级列表 → 实际安装情况」解析，缺字体自动降级，
   避免在没装 Times New Roman 的机器上画出一堆方框。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Dict, List, Optional, Tuple

import matplotlib
from matplotlib import font_manager
import matplotlib.pyplot as plt

# --------------------------------------------------------------------- 配色
# 全部取自期刊常用色板，且对色觉障碍友好（红绿不直接对比）。
# key 是稳定 id（写进配置与日志），显示名在 i18n.PALETTE_LABELS 里。
PALETTES: Dict[str, List[str]] = {
    "nature": ["#E64B35", "#4DBBD5", "#00A087", "#3C5488",
               "#8491B4", "#91D1C2", "#DC0000", "#7E6148"],
    "science": ["#3B4992", "#EE0000", "#008B45", "#631879",
                "#008280", "#BB0021", "#5F559B", "#A20056"],
    "nejm": ["#1B2A41", "#2E4756", "#0F4C5C", "#5B8E7D",
             "#C36A2D", "#8E5A44", "#3E7C8C", "#A3B18A"],
    "okabe_ito": ["#000000", "#E69F00", "#56B4E9", "#009E73",
                  "#F0E442", "#0072B2", "#D55E00", "#CC79A7"],
    "grayscale": ["#000000", "#4D4D4D", "#7F7F7F", "#A6A6A6",
                  "#BFBFBF", "#D9D9D9", "#1A1A1A", "#666666"],
    "contrast": ["#0072B2", "#D55E00", "#009E73", "#CC79A7",
                 "#E69F00", "#56B4E9", "#000000", "#7E6148"],
}

# --------------------------------------------------------------------- 字体
_LATIN_SERIF = ["Times New Roman", "Liberation Serif", "Nimbus Roman", "DejaVu Serif"]
_LATIN_SANS = ["Arial", "Helvetica", "Liberation Sans", "Nimbus Sans", "DejaVu Sans"]
_LATIN_MONO = ["Consolas", "DejaVu Sans Mono", "Courier New"]
# 中文字体（中文标签必须能显示，否则全是方框）
_CJK = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Noto Sans CJK JP",
        "Source Han Sans SC", "WenQuanYi Zen Hei", "PingFang SC", "Heiti SC",
        "Microsoft JhengHei", "DengXian", "Arial Unicode MS"]
# 精确匹配落空时的兜底：名字里带这些片段的，也算中文字体。
#
# 为什么需要这一层：Debian 的 fonts-noto-cjk 装的是 .ttc 集合
# （NotoSansCJK-Regular.ttc 里含 JP/KR/SC/TC/HK 五个字体面）。
# matplotlib 会把集合里每个面都登记上（font_manager.py 的 addfont 会遍历 face_index），
# 但不同发行版、不同版本里**排在第一的面未必是 SC**，
# 一旦精确匹配落空 → 中文字体为 None → 图上的中文全是方框。
# 这个坑只在 Linux 上出现：Windows 上 Microsoft YaHei 一定命中，开发机永远看不出来。
_CJK_HINTS = ("noto sans cjk", "noto sans sc", "noto serif cjk", "noto serif sc",
              "source han", "wenquanyi", "microsoft yahei", "simhei", "simsun",
              "pingfang", "heiti", "dengxian", "jhenghei", "noto sans mono cjk",
              "unifont", "sarasa")

FONT_KINDS = {
    "sans": "sans",
    "serif": "serif",
    "mono": "mono",
}
# 显示名在 i18n.FONT_LABELS 里；这里只保留 id -> 类型码


# --------------------------------------------------------------------- 尺寸
@dataclass
class SizePreset:
    font_size: float = 9.0        # 正文字号
    title_size: float = 10.0      # 标题
    label_size: float = 10.0      # 坐标轴标题
    legend_size: float = 9.0      # 图例
    tick_size: float = 8.0        # 刻度
    line_width: float = 1.1       # 折线宽度
    marker_size: float = 4.5      # 标记大小
    tick_pad: float = 3.5         # 刻度与轴线间距
    axis_width: float = 0.8       # 轴线宽度


SIZE_PRESETS: Dict[str, SizePreset] = {
    "final": SizePreset(
        font_size=7, title_size=8, label_size=8, legend_size=7, tick_size=7,
        line_width=0.8, marker_size=3.2, tick_pad=2.0, axis_width=0.6),
    "standard": SizePreset(),
    "presentation": SizePreset(
        font_size=12, title_size=13, label_size=12, legend_size=11, tick_size=10,
        line_width=1.6, marker_size=6.0, tick_pad=5.0, axis_width=1.0),
}

# 画布尺寸（英寸）：期刊单栏 85mm≈3.35in，双栏 180mm≈7.09in
FIGURE_SIZES: Dict[str, Tuple[float, float]] = {
    "single": (3.35, 2.60),
    "double": (7.09, 4.40),
    "wide": (9.00, 5.06),
    "square": (5.00, 5.00),
}


# --------------------------------------------------------------------- 配置
@dataclass
class StyleConfig:
    palette: str = "nature"
    size_preset: str = "standard"
    font_kind: str = "sans"
    figure_size: str = "double"
    dpi: int = 300
    svg_fonttype: str = "none"        # none = SVG 里文字可编辑；path = 转路径，任何设备显示一致
    white_background: bool = True
    show_grid: bool = True
    title: str = ""
    x_label: str = ""
    y_label: str = ""
    legend_loc: str = "best"


# --------------------------------------------------------------------- 解析
def _installed_fonts() -> set:
    try:
        return {f.name for f in font_manager.fontManager.ttflist}
    except Exception:
        return set()


def pick_cjk_font(available) -> Optional[str]:
    """
    在给定的字体名集合里挑一个能显示中文的字体；挑不到就返回 None。

    两级策略：
      1. 精确命中 _CJK 首选名单（保证挑到的是公认好看的那个）
      2. 落空时按特征词再找一遍（覆盖 .ttc 集合里排第一的不是 SC 这类情况）

    只给西文字体时必须返回 None —— 否则西文会被中文字体接管，字形难看。
    """
    names = set(available)
    for cand in _CJK:
        if cand in names:
            return cand
    lowered = sorted((n.lower(), n) for n in names)
    for hint in _CJK_HINTS:
        for low, orig in lowered:
            if hint in low:
                return orig
    return None


def resolve_fonts(kind: str = "sans") -> Tuple[str, Optional[str]]:
    """返回 (西文字体名, 中文字体名)。找不到西文时退回 DejaVu Sans。"""
    have = _installed_fonts()

    def pick(cands: List[str]) -> Optional[str]:
        for c in cands:
            if c in have:
                return c
        return None

    if kind == "serif":
        lat = pick(_LATIN_SERIF) or pick(_LATIN_SANS)
    elif kind == "mono":
        lat = pick(_LATIN_MONO) or pick(_LATIN_SANS)
    else:
        lat = pick(_LATIN_SANS) or pick(_LATIN_SERIF)
    cjk = pick_cjk_font(have)
    return (lat or "DejaVu Sans"), cjk


def _figure_size(name: str, custom: Optional[Tuple[float, float]] = None) -> Tuple[float, float]:
    if custom:
        return float(custom[0]), float(custom[1])
    return FIGURE_SIZES.get(name, FIGURE_SIZES["double"])


# --------------------------------------------------------------------- 应用
def apply_style(cfg: StyleConfig) -> dict:
    """把风格写进 matplotlib 全局 rcParams，并返回解析后的有效参数。"""
    sp = SIZE_PRESETS.get(cfg.size_preset) or SIZE_PRESETS["standard"]
    kind = FONT_KINDS.get(cfg.font_kind, "sans")
    latin, cjk = resolve_fonts(kind)
    colors = PALETTES.get(cfg.palette) or PALETTES["nature"]

    # font.family 给「具体字体名列表」→ matplotlib 3.6+ 支持逐字符回退，
    # 西文走 Arial、汉字自动落到中文字体，不会出现方框。
    families = [latin] + ([cjk] if cjk else [])

    rc = {
        "figure.dpi": 110,
        "savefig.dpi": int(cfg.dpi),
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02,
        "font.family": families,
        "font.size": sp.font_size,
        "axes.titlesize": sp.title_size,
        "axes.labelsize": sp.label_size,
        "legend.fontsize": sp.legend_size,
        "xtick.labelsize": sp.tick_size,
        "ytick.labelsize": sp.tick_size,
        "axes.linewidth": sp.axis_width,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": bool(cfg.show_grid),
        "grid.color": "#D9D9D9",
        "grid.linewidth": 0.5,
        "grid.alpha": 0.8,
        "axes.axisbelow": True,
        "axes.unicode_minus": False,      # 中文字体下负号显示成方框的经典坑
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.size": 3,
        "ytick.major.size": 3,
        "xtick.major.pad": sp.tick_pad,
        "ytick.major.pad": sp.tick_pad,
        "xtick.major.width": sp.axis_width,
        "ytick.major.width": sp.axis_width,
        "legend.frameon": False,
        "lines.linewidth": sp.line_width,
        "lines.markersize": sp.marker_size,
        "svg.fonttype": cfg.svg_fonttype,
        "svg.hashsalt": "expviz",
        "figure.facecolor": "white" if cfg.white_background else "none",
        "axes.facecolor": "white" if cfg.white_background else "none",
        "savefig.facecolor": "white" if cfg.white_background else "none",
        "figure.constrained_layout.use": True,
    }
    plt.rcParams.update(rc)

    resolved = {
        "latin": latin,
        "cjk": cjk,
        "families": families,
        "colors": colors,
        "size": asdict(sp),
        "palette": cfg.palette,
        "size_preset": cfg.size_preset,
        "font_kind": cfg.font_kind,
    }
    # 关键：返回的 dict 必须**直接可喂给 rc_block() 和 viz.py**。
    # 之前这里返回的是另一套键名（latin/cjk/colors），而 rc_block 读的是
    # latin_font/cjk_font/palette_colors —— 键名对不上，中文字体和配色会被静默丢掉，
    # 图上全是方框、颜色退化成默认色，且不报任何错。
    out = style_to_dict(cfg, resolved)
    out["resolved"] = resolved
    out["families"] = families
    out["colors"] = colors
    out["size"] = asdict(sp)
    return out


def style_to_dict(cfg: StyleConfig, resolved: dict) -> dict:
    """导出成可 JSON 化的 dict，供源码生成与「复现参数」展示使用。"""
    return {
        "palette": resolved.get("palette", cfg.palette),
        "palette_colors": resolved.get("colors", []),
        "size_preset": resolved.get("size_preset", cfg.size_preset),
        "font_kind": resolved.get("font_kind", cfg.font_kind),
        "latin_font": resolved.get("latin", ""),
        "cjk_font": resolved.get("cjk", "") or "",
        "size": resolved.get("size", {}),
        "dpi": int(cfg.dpi),
        "svg_fonttype": cfg.svg_fonttype,
        "white_background": bool(cfg.white_background),
        "show_grid": bool(cfg.show_grid),
        "title": cfg.title,
        "x_label": cfg.x_label,
        "y_label": cfg.y_label,
    }


def rc_block(style: dict) -> str:
    """生成可内联到独立脚本里的 rcParams 设置代码。"""
    size = style.get("size", {})
    families = [f for f in [style.get("latin_font"), style.get("cjk_font")] if f]
    white = style.get("white_background", True)
    grid = style.get("show_grid", True)
    fam_repr = "[" + ", ".join(repr(f) for f in families) + "]" if families else "['sans-serif']"
    # 颜色值先算好再拼进去 —— **不要**写成 f"{'\'white\'' if white else ...}"。
    # f-string 的表达式部分里带反斜杠，要到 Python 3.12（PEP 701）才合法；
    # 在 3.11 上那是 SyntaxError，整个 app 连导入都进不去。
    # 这台机器上只有 3.13，开发时看不出来；是加了「多 Python 版本」验证才炸出来的。
    face = "'white'" if white else "'none'"
    return (
        "import matplotlib.pyplot as plt\n"
        "plt.rcParams.update({\n"
        f"    'font.family': {fam_repr},\n"
        f"    'font.size': {size.get('font_size', 9)},\n"
        f"    'axes.titlesize': {size.get('title_size', 10)},\n"
        f"    'axes.labelsize': {size.get('label_size', 10)},\n"
        f"    'legend.fontsize': {size.get('legend_size', 9)},\n"
        f"    'xtick.labelsize': {size.get('tick_size', 8)},\n"
        f"    'ytick.labelsize': {size.get('tick_size', 8)},\n"
        f"    'axes.linewidth': {size.get('axis_width', 0.8)},\n"
        "    'axes.spines.top': False,\n"
        "    'axes.spines.right': False,\n"
        f"    'axes.grid': {bool(grid)},\n"
        "    'grid.color': '#D9D9D9',\n"
        "    'grid.linewidth': 0.5,\n"
        "    'grid.alpha': 0.8,\n"
        "    'axes.axisbelow': True,\n"
        "    'axes.unicode_minus': False,\n"
        "    'legend.frameon': False,\n"
        f"    'lines.linewidth': {size.get('line_width', 1.1)},\n"
        f"    'lines.markersize': {size.get('marker_size', 4.5)},\n"
        f"    'svg.fonttype': {style.get('svg_fonttype', 'none')!r},\n"
        f"    'figure.facecolor': {face},\n"
        f"    'axes.facecolor': {face},\n"
        f"    'savefig.facecolor': {face},\n"
        "})\n"
    )
