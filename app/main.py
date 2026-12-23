# -*- coding: utf-8 -*-
"""
实验数据可视化工具 · 主程序（Streamlit）

面向生物实验的老师和学生：
- 拖进来就能看，不需要写任何代码
- 图表默认就是期刊投稿的样式
- 导出的 PNG / SVG / Python 源码一键拿走
- 界面中英双语，切换语言不会影响已生成的文件名
"""
from __future__ import annotations

import io as _io
import os
import sys
import zipfile
from typing import List

# 保证能 import 到同目录的模块（Streamlit 运行时 cwd 可能不是脚本目录）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np
import pandas as pd
import streamlit as st

import dataio
import i18n
import theme
import userconf
import viz

APP_VERSION = "1.0.0"


# ====================================================================== 语言
def current_lang() -> str:
    """界面语言：优先用户在侧边栏选过的，否则按系统语言猜。"""
    if "lang" not in st.session_state:
        st.session_state["lang"] = userconf.get_lang()
    return st.session_state["lang"]


def tr(key: str, **kwargs) -> str:
    return i18n.tr(key, current_lang(), **kwargs)


# ====================================================================== 示例数据
@st.cache_data(show_spinner=False)
def sample_data(lang: str = "zh") -> pd.DataFrame:
    """内置示例数据，让用户不用准备文件就能先试用。"""
    names = (("对照组", "低剂量组", "高剂量组") if lang == "zh"
             else ("Control", "Low dose", "High dose"))
    cols = (("分组", "重复", "时间(h)", "存活率(%)", "细胞密度") if lang == "zh"
            else ("Group", "Replicate", "Time (h)", "Survival (%)", "Cell density"))
    rng = np.random.default_rng(20240101)
    rows = []
    plan = {
        names[0]: (10.0, 0.9, 1.6),
        names[1]: (18.0, 1.3, 2.1),
        names[2]: (27.0, 1.8, 2.6),
    }
    for g, (base, slope, sd) in plan.items():
        for rep in range(1, 9):
            for t in (0, 2, 4, 6, 8):
                rows.append({
                    cols[0]: g,
                    cols[1]: rep,
                    cols[2]: t,
                    cols[3]: round(base + slope * t + rng.normal(0, sd), 2),
                    cols[4]: int(base * 120 + rng.normal(0, 40)),
                })
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def load_bytes(name: str, data: bytes, lang: str = "zh"):
    return dataio.read_upload(name, data, lang)


# ====================================================================== 侧边栏
def sidebar() -> dict:
    lang = current_lang()
    with st.sidebar:
        # 语言切换放在最顶上：任何时候都能一眼找到并切换
        picked = st.radio(
            i18n.tr("language", lang),
            options=list(i18n.LANG_ORDER),
            index=list(i18n.LANG_ORDER).index(lang),
            format_func=lambda c: i18n.LANG_NAMES[c],
            horizontal=True,
        )
        if picked != lang:
            st.session_state["lang"] = picked
            userconf.set_lang(picked)
            st.rerun()

        st.markdown(f"### 📊 {i18n.tr('app_title', lang)}")
        st.caption(f"v{APP_VERSION} · {i18n.tr('app_tagline', lang)}")

        st.markdown(f"#### {i18n.tr('sec_load', lang)}")
        uploaded = st.file_uploader(
            i18n.tr("upload_label", lang),
            # .xlsm / .xltx 也放进来：dataio.read_upload() 本来就能读它们，
            # 控件却先给过滤掉了，那段分支等于永远走不到。
            type=["csv", "xlsx", "xlsm", "xltx", "xls", "tsv", "txt"],
            accept_multiple_files=False,
            help=i18n.tr("upload_help", lang),
        )
        if st.button(i18n.tr("use_sample", lang), width="stretch"):
            st.session_state["use_sample"] = True
        st.divider()

        st.markdown(f"#### {i18n.tr('sec_chart', lang)}")
        chart_label = st.selectbox(
            i18n.tr("chart_pick", lang),
            options=i18n.options(i18n.CHART_LABELS, lang),
            index=0,
        )
        chart_type = i18n.reverse(i18n.CHART_LABELS, lang).get(chart_label, "line")

        st.markdown(f"#### {i18n.tr('sec_style', lang)}")
        palette_label = st.selectbox(
            i18n.tr("style_palette", lang),
            options=i18n.options(i18n.PALETTE_LABELS, lang), index=0)
        palette = i18n.reverse(i18n.PALETTE_LABELS, lang)[palette_label]

        size_label = st.selectbox(
            i18n.tr("style_size", lang),
            options=i18n.options(i18n.SIZE_LABELS, lang), index=1)
        size_preset = i18n.reverse(i18n.SIZE_LABELS, lang)[size_label]

        font_label = st.selectbox(
            i18n.tr("style_font", lang),
            options=i18n.options(i18n.FONT_LABELS, lang), index=0)
        font_kind = i18n.reverse(i18n.FONT_LABELS, lang)[font_label]

        canvas_label = st.selectbox(
            i18n.tr("style_canvas", lang),
            options=i18n.options(i18n.CANVAS_LABELS, lang), index=1)
        figure_size = i18n.reverse(i18n.CANVAS_LABELS, lang)[canvas_label]

        dpi = st.select_slider(i18n.tr("style_dpi", lang),
                               options=[150, 300, 600], value=300)
        with st.expander(i18n.tr("style_more", lang), expanded=False):
            show_grid = st.checkbox(i18n.tr("style_grid", lang), value=True)
            white_bg = st.checkbox(i18n.tr("style_white_bg", lang), value=True)
            svg_fonttype = st.selectbox(
                i18n.tr("style_svg_font", lang),
                options=["none", "path"],
                format_func=lambda v: i18n.tr("svg_font_keep" if v == "none"
                                              else "svg_font_path", lang),
                index=0,
            )
            title = st.text_input(i18n.tr("style_title", lang), value="")
            x_label = st.text_input(i18n.tr("style_xlabel", lang), value="")
            y_label = st.text_input(i18n.tr("style_ylabel", lang), value="")

        st.markdown(f"#### {i18n.tr('sec_clean', lang)}")
        missing_strategy = st.radio(
            i18n.tr("clean_missing", lang),
            options=["keep", "drop", "fill"],
            format_func=lambda v: i18n.tr(
                {"keep": "missing_keep", "drop": "missing_drop",
                 "fill": "missing_fill"}[v], lang),
            index=0,
        )
        drop_dup = st.checkbox(i18n.tr("clean_dup", lang), value=True)

    return {
        "lang": lang,
        "uploaded": uploaded,
        "chart_type": chart_type,
        "palette": palette,
        "size_preset": size_preset,
        "font_kind": font_kind,
        "figure_size": figure_size,
        "dpi": dpi,
        "show_grid": show_grid,
        "white_bg": white_bg,
        "svg_fonttype": svg_fonttype,
        "title": title,
        "x_label": x_label,
        "y_label": y_label,
        "missing_strategy": missing_strategy,
        "drop_dup": drop_dup,
    }


# ====================================================================== 列选择
def _default_x_index(chart_type: str, roles: dataio.ColumnRoles, xs: List[str]) -> int:
    """
    给 X 轴挑一个像样的默认列。

    - 折线图：时间列 → 数值列 → 分类列
    - 柱状图：分组列 → 时间列 → 数值列

    柱状图默认选分组列，是因为生物实验里最常见的诉求就是
    「把各处理组的指标均值 + 误差棒画出来」。之前分组列根本不在候选里，
    默认只能落到「重复」这种重复编号上，画出来毫无意义。
    """
    def idx_of(col: str) -> int:
        return xs.index(col) if col in xs else -1

    order: List[str]
    if chart_type == "bar":
        order = list(roles.group_candidates) + list(roles.time) + list(roles.numeric)
    else:
        order = list(roles.time) + list(roles.numeric) + list(roles.categorical)
    for col in order:
        i = idx_of(col)
        if i >= 0:
            return i
    return 0


def pick_columns(st_, df: pd.DataFrame, roles: dataio.ColumnRoles,
                 chart_type: str, lang: str) -> viz.ChartSpec:
    """按图表类型给出合适的列选择控件，并返回 ChartSpec。"""
    spec = viz.ChartSpec(chart_type=chart_type, lang=lang)

    num = roles.numeric
    grp = roles.group_candidates
    xs = roles.x_candidates
    no_group = i18n.tr("no_group", lang)

    if chart_type == "heatmap":
        kind = st_.radio(
            i18n.tr("heat_kind", lang), ["corr", "pivot"],
            format_func=lambda v: i18n.tr("heat_corr" if v == "corr"
                                          else "heat_pivot", lang),
            index=0)
        spec.heat_kind = kind
        if kind == "corr":
            default = num[:6]
            spec.heat_cols = st_.multiselect(
                i18n.tr("pick_heat_cols", lang), num, default=default)
            corr_label = st_.radio(
                i18n.tr("pick_corr", lang),
                [i18n.tr("corr_pearson", lang), i18n.tr("corr_spearman", lang)],
                index=0)
            spec.corr_method = ("spearman"
                                if corr_label == i18n.tr("corr_spearman", lang)
                                else "pearson")
            if len(spec.heat_cols) < 2:
                st_.warning(i18n.tr("warn_corr_cols", lang))
        else:
            if not grp:
                st_.warning(i18n.tr("warn_heat_group", lang))
            spec.group = st_.selectbox(i18n.tr("pick_heat_row", lang),
                                       grp if grp else list(df.columns), index=0)
            # 列和分组不能选成同一列：pivot_table(index=a, columns=a)
            # 不会报错，但会算出重复列的无意义矩阵。
            x_opts = [c for c in (xs if xs else list(df.columns))
                      if c != spec.group]
            if not x_opts:
                x_opts = [c for c in df.columns if c != spec.group]
            spec.x = st_.selectbox(i18n.tr("pick_heat_col", lang),
                                   x_opts or list(df.columns), index=0)
            spec.y = st_.selectbox(i18n.tr("pick_heat_val", lang),
                                   num if num else list(df.columns), index=0)
            agg_label = st_.selectbox(i18n.tr("pick_agg", lang),
                                      i18n.options(i18n.AGG_LABELS, lang), index=0)
            spec.agg = i18n.reverse(i18n.AGG_LABELS, lang)[agg_label]
        return spec

    if chart_type == "scatter":
        spec.x = st_.selectbox(i18n.tr("pick_x_var", lang),
                               num if num else list(df.columns), index=0)
        spec.y = st_.selectbox(i18n.tr("pick_y_var", lang),
                               num if num else list(df.columns),
                               index=min(1, max(len(num) - 1, 0)) if len(num) > 1 else 0)
        spec.group = st_.selectbox(i18n.tr("pick_group_color", lang),
                                    [no_group] + grp, index=0)
        if spec.group == no_group:
            spec.group = ""
        spec.trend = st_.checkbox(i18n.tr("pick_trend", lang), value=True)
        return spec

    if chart_type == "box":
        spec.y = st_.selectbox(i18n.tr("pick_stat", lang),
                               num if num else list(df.columns), index=0)
        spec.group = st_.selectbox(i18n.tr("pick_group", lang),
                                   [no_group] + grp, index=0)
        if spec.group == no_group:
            spec.group = ""
        spec.jitter = st_.checkbox(i18n.tr("pick_jitter", lang), value=True)
        spec.notch = st_.checkbox(i18n.tr("pick_notch", lang), value=False)
        return spec

    # line / bar
    x_opts = xs if xs else list(df.columns)
    spec.x = st_.selectbox(i18n.tr("pick_x", lang), x_opts,
                            index=_default_x_index(chart_type, roles, x_opts))
    if chart_type == "line":
        spec.ys = st_.multiselect(i18n.tr("pick_ys", lang), num, default=num[:2])
    else:
        spec.ys = [st_.selectbox(i18n.tr("pick_y", lang),
                                  num if num else list(df.columns), index=0)]
    spec.group = st_.selectbox(i18n.tr("pick_group", lang),
                               [no_group] + [g for g in grp if g != spec.x],
                               index=0)
    if spec.group == no_group:
        spec.group = ""
    agg_label = st_.selectbox(i18n.tr("pick_agg", lang),
                               i18n.options(i18n.AGG_LABELS, lang), index=0)
    spec.agg = i18n.reverse(i18n.AGG_LABELS, lang)[agg_label]
    err_label = st_.radio(i18n.tr("pick_error", lang),
                           i18n.options(i18n.ERROR_LABELS, lang), index=0)
    spec.error = i18n.reverse(i18n.ERROR_LABELS, lang)[err_label]
    return spec


# ====================================================================== 主流程
def main() -> None:
    cfg = sidebar()
    lang = cfg["lang"]

    st.set_page_config(
        page_title=i18n.tr("app_title", lang),
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # ---- 取数据 ----
    df = None
    source_name = ""
    notes = []
    load_warnings = []

    if cfg["uploaded"] is not None:
        try:
            res = load_bytes(cfg["uploaded"].name, cfg["uploaded"].getvalue(), lang)
            df = res.df
            source_name = res.source
            notes = res.notes
            load_warnings = res.warnings
        except Exception as exc:
            st.error(i18n.tr("read_failed", lang, err=exc))
    elif st.session_state.get("use_sample"):
        df = sample_data(lang)
        source_name = i18n.tr("sample_source", lang)
        notes = [i18n.tr("sample_note", lang)]

    if df is None:
        st.title(f"📊 {i18n.tr('empty_title', lang)}")
        st.markdown(i18n.tr("empty_intro", lang))
        st.info(i18n.tr("empty_local", lang))
        st.info(i18n.tr("empty_hint", lang))
        return

    # ---- 清洗 ----
    cleaned, report = dataio.clean_table(df,
                                         missing_strategy=cfg["missing_strategy"],
                                         drop_duplicates=cfg["drop_dup"],
                                         lang=lang)
    roles = dataio.detect_roles(cleaned)

    if cleaned.empty:
        st.error(i18n.tr("clean_empty", lang))
        return

    # ---- 样式 ----
    style_cfg = theme.StyleConfig(
        palette=cfg["palette"],
        size_preset=cfg["size_preset"],
        font_kind=cfg["font_kind"],
        figure_size=cfg["figure_size"],
        dpi=cfg["dpi"],
        svg_fonttype=cfg["svg_fonttype"],
        white_background=cfg["white_bg"],
        show_grid=cfg["show_grid"],
        title=cfg["title"],
        x_label=cfg["x_label"],
        y_label=cfg["y_label"],
    )
    style = theme.apply_style(style_cfg)

    tabs = st.tabs([f"📋 {i18n.tr('tab_data', lang)}",
                    f"📈 {i18n.tr('tab_chart', lang)}",
                    f"💾 {i18n.tr('tab_export', lang)}"])

    # ======================= Tab 1: 数据与清洗 =======================
    with tabs[0]:
        st.markdown(i18n.tr("data_source", lang, name=source_name))
        for n in notes:
            st.caption(f"ℹ️ {n}")
        for w in load_warnings:
            st.warning(w)

        c1, c2 = st.columns([3, 2])
        with c1:
            st.markdown(f"**{i18n.tr('preview_title', lang)}**")
            st.dataframe(cleaned.head(200), width="stretch")
            if len(cleaned) > 200:
                st.caption(i18n.tr("preview_rows", lang, n=len(cleaned), m=200))
        with c2:
            st.markdown(f"**{i18n.tr('roles_title', lang)}**")
            st.dataframe(dataio.summarize(cleaned, lang), width="stretch")

        st.markdown(f"**{i18n.tr('clean_title', lang)}**")
        st.write(i18n.tr("clean_shape", lang,
                         a=report.original_rows, b=report.final_rows,
                         c=report.original_cols, d=report.final_cols))
        if report.notes:
            for n in report.notes:
                st.markdown(f"- {n}")
        else:
            st.caption(i18n.tr("clean_noop", lang))

    # ======================= Tab 2: 图表 =======================
    with tabs[1]:
        spec = pick_columns(st, cleaned, roles, cfg["chart_type"], lang)
        spec.figure_size = theme.FIGURE_SIZES.get(cfg["figure_size"], (7.09, 4.40))

        # 侧边栏里填的图标题 / X 轴标题 / Y 轴标题必须真的传进 ChartSpec。
        #
        # 之前这三个值只进了 theme.StyleConfig，而 viz.py 画图时读的是
        # spec.title / spec.x_label / spec.y_label —— 两边字段来源不一致，
        # 结果就是用户填的东西**全部静默失效**：界面不报错，图上什么都没有。
        spec.title = cfg["title"]
        spec.x_label = cfg["x_label"]
        spec.y_label = cfg["y_label"]

        # 轴标题兜底：用列名
        if not spec.x_label:
            spec.x_label = spec.x
        if not spec.y_label:
            if spec.chart_type in ("scatter", "box"):
                spec.y_label = spec.y
            elif spec.ys:
                spec.y_label = " / ".join(spec.ys)

        try:
            fig, code = viz.render(cfg["chart_type"], cleaned, spec, style)
        except Exception as exc:
            st.error(i18n.tr("chart_failed", lang, err=exc))
            st.caption(i18n.tr("chart_failed_hint", lang))
            st.stop()

        st.pyplot(fig, width="stretch")
        st.caption("📌 " + i18n.tr("current_config", lang,
                                    summary=viz.spec_summary(spec, lang)))
        cjk = (i18n.tr("cjk_suffix", lang, cjk=style["cjk_font"])
               if style.get("cjk_font") else "")
        st.caption(i18n.tr("font_info", lang, latin=style["latin_font"], cjk=cjk,
                            palette=i18n.label_of(
                                i18n.PALETTE_LABELS.get(style["palette"],
                                                        ("", style["palette"])), lang)))

    # ======================= Tab 3: 导出 =======================
    with tabs[2]:
        st.markdown(f"### {i18n.tr('export_title', lang)}")
        st.caption(i18n.tr("export_intro", lang))

        try:
            png = viz.fig_to_bytes(fig, "png", dpi=cfg["dpi"])
            png600 = viz.fig_to_bytes(fig, "png", dpi=600)
            svg = viz.fig_to_bytes(fig, "svg")
            csv_bytes = viz.export_data_csv(cleaned, spec)
        except Exception as exc:
            st.error(i18n.tr("chart_failed", lang, err=exc))
            st.stop()

        base = viz.EXPORT_FILENAMES.get(cfg["chart_type"], "chart")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.download_button("⬇️ " + i18n.tr("export_png", lang, dpi=cfg["dpi"]),
                               data=png, file_name=f"{base}.png", mime="image/png",
                               width="stretch")
            st.download_button("⬇️ " + i18n.tr("export_png600", lang),
                               data=png600, file_name=f"{base}_600dpi.png",
                               mime="image/png", width="stretch")
        with c2:
            st.download_button("⬇️ " + i18n.tr("export_svg", lang),
                               data=svg, file_name=f"{base}.svg", mime="image/svg+xml",
                               width="stretch")
            st.download_button("⬇️ " + i18n.tr("export_csv", lang),
                               data=csv_bytes, file_name=viz.DATA_CSV_NAME,
                               mime="text/csv", width="stretch")
        with c3:
            st.download_button("⬇️ " + i18n.tr("export_py", lang),
                               data=code.encode("utf-8"), file_name=f"{base}.py",
                               mime="text/x-python", width="stretch")

            buf = _io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(f"{base}.png", png)
                z.writestr(f"{base}.svg", svg)
                z.writestr(f"{base}.py", code)
                z.writestr(viz.DATA_CSV_NAME, csv_bytes)
            st.download_button("⬇️ " + i18n.tr("export_zip", lang),
                               data=buf.getvalue(), file_name=f"{base}_export.zip",
                               mime="application/zip", width="stretch")

        st.markdown(f"#### {i18n.tr('export_source_title', lang)}")
        st.caption(i18n.tr("export_source_hint", lang))
        st.code(code, language="python")

        st.markdown(f"#### {i18n.tr('export_checklist', lang)}")
        st.markdown(i18n.tr("export_checklist_body", lang))


if __name__ == "__main__":
    main()
