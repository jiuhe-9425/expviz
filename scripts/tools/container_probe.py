# -*- coding: utf-8 -*-
"""在**镜像内部**真跑一遍：字体解析 + 数据 → 清洗 → 出图。

为什么要有这个探针：

    服务能起来、健康检查 200，只能证明「Streamlit 启动了」。
    但镜像里最容易坏、又最难从外面看见的是这两件事：
      · 字体装没装对（图上的中文是不是方框）
      · 依赖裁剪之后 app 的代码还能不能跑
    所以直接在容器里跑 app 自己的代码，而不是只看端口通不通。

用法（把本文件挂进容器里跑）：
    docker run --rm -v "<本文件绝对路径>:/probe.py:ro" expviz:1.0 python /probe.py

成功时最后一行是 ALL_OK，退出码 0。
"""
import sys

sys.path.insert(0, "/app/app")

import matplotlib

matplotlib.use("Agg")
import theme

latin, cjk = theme.resolve_fonts()
print("FONTS| latin=%r cjk=%r" % (latin, cjk))
if not cjk:
    # 镜像里没找到中文字体 → 图上的中文会是方框
    print("CJK_FONT_MISSING")
    sys.exit(2)

import pandas as pd

import dataio
import viz

df = pd.DataFrame({
    "group": ["对照", "对照", "实验", "实验"],
    "time": [0, 1, 0, 1],
    "value": [1.0, 2.0, 3.0, 4.0],
})
cleaned, report = dataio.clean_table(df, missing_strategy="keep")
spec = viz.ChartSpec(chart_type="line", x="time", ys=["value"], title="中文标题")
fig, code = viz.render("line", cleaned, spec, theme.apply_style(theme.StyleConfig()))
png = viz.fig_to_bytes(fig, "png")
svg = viz.fig_to_bytes(fig, "svg")
print("PNG| bytes=%d" % len(png))
print("SVG| bytes=%d" % len(svg))
print("CODE| chars=%d" % len(code))
if len(png) < 3000:
    print("PNG_TOO_SMALL")
    sys.exit(3)
print("ALL_OK")
