# -*- coding: utf-8 -*-
"""
界面文案总表（中文 / English）。

设计约定：
1. 每条文案写成 `(中文, English)` 元组，**顺序固定**：索引 0 = zh，索引 1 = en。
2. 新增语言 = 在元组里再加一项 + 改 `LANG_ORDER`，其余代码不用动。
3. **不允许在业务代码里直接写死文案** —— 一律走 `tr(key, lang)`。
   这样「漏翻一条」会被 i18n 测试当场抓出来，而不是在某个页面里露出半截中文。
4. 占位符用 `{}` 命名，调用时用 `tr("key", lang, name=...)` 传参。
"""
from __future__ import annotations

import locale
import os
import sys

# 语言代码 -> 界面显示名
LANG_NAMES = {"zh": "中文", "en": "English"}
LANG_ORDER = ["zh", "en"]
DEFAULT_LANG = "zh"

_ZH, _EN = 0, 1

# ---------------------------------------------------------------------------
# 文案表
# ---------------------------------------------------------------------------
STRINGS = {
    # ---------------- 通用 ----------------
    "app_title": ("实验数据可视化工具", "Experimental Data Visualization Tool"),
    "app_tagline": ("全程本地运行，数据不出本机",
                     "Runs entirely on your machine. Data never leaves it."),
    "version": ("版本", "Version"),
    "language": ("界面语言", "Language"),
    "ok": ("好", "OK"),

    # ---------------- 侧边栏：数据 ----------------
    "sec_load": ("1. 载入数据", "1. Load data"),
    "upload_label": ("把 CSV 或 Excel 文件拖到这里",
                     "Drag a CSV or Excel file here"),
    "upload_help": ("支持 .csv / .xlsx / .xls。中文 CSV（GBK 编码）也能直接打开。",
                    "Supports .csv / .xlsx / .xls. Chinese CSV (GBK) opens correctly."),
    "use_sample": ("没有文件？先用示例数据试试",
                   "No file? Try the built-in sample data"),
    "sec_chart": ("2. 图表类型", "2. Chart type"),
    "chart_pick": ("选择图表", "Choose a chart"),
    "sec_style": ("3. 出版样式", "3. Publication style"),
    "style_palette": ("配色方案", "Colour palette"),
    "style_size": ("字号", "Font size"),
    "style_font": ("字体", "Font"),
    "style_canvas": ("画布尺寸", "Canvas size"),
    "style_dpi": ("导出分辨率 (DPI)", "Export resolution (DPI)"),
    "style_more": ("更多样式选项", "More style options"),
    "style_grid": ("显示网格线", "Show grid lines"),
    "style_white_bg": ("白色背景（投稿用）", "White background (for submission)"),
    "style_svg_font": ("SVG 文字处理", "SVG text handling"),
    "svg_font_keep": ("保留文字（可在矢量软件里编辑）",
                       "Keep text (editable in vector editors)"),
    "svg_font_path": ("转成路径（任何设备显示都一致）",
                       "Convert to paths (identical on every device)"),
    "style_title": ("图标题（留空则不显示）", "Title (leave empty to hide)"),
    "style_xlabel": ("X 轴标题", "X axis label"),
    "style_ylabel": ("Y 轴标题", "Y axis label"),
    "sec_clean": ("4. 清洗选项", "4. Data cleaning"),
    "clean_missing": ("缺失值怎么处理", "How to handle missing values"),
    "missing_keep": ("保留（绘图时跳过）", "Keep (skipped while plotting)"),
    "missing_drop": ("删除缺失行", "Drop rows with missing values"),
    "missing_fill": ("自动填充", "Fill automatically"),
    "clean_dup": ("删除重复行", "Remove duplicate rows"),

    # ---------------- 标签页 ----------------
    "tab_data": ("数据与清洗", "Data & cleaning"),
    "tab_chart": ("图表", "Chart"),
    "tab_export": ("导出与源码", "Export & source code"),

    # ---------------- 空状态 ----------------
    "empty_title": ("实验数据可视化工具", "Experimental Data Visualization Tool"),
    "empty_intro": (
        """把实验原始数据（**CSV** 或 **Excel**）拖到左边的上传框里，程序会自动

1. **清洗数据** —— 清理列名、识别数值列、处理缺失值、去掉重复行
2. **认出列的角色** —— 哪些是数值列、哪些是分组列、哪些是时间轴，不用你指定
3. **画学术标准图** —— 折线图 / 柱状图 / 散点图 / 热图 / 箱线图，字体字号配色按期刊要求预设
4. **一键导出** —— 高清 PNG、矢量 SVG，以及**对应的 Python 源码**（方便你二次调整）""",
        """Drop your raw experimental data (**CSV** or **Excel**) into the upload box on the
left and the tool will:

1. **Clean the data** — tidy column names, detect numeric columns, handle missing
   values, drop duplicate rows
2. **Work out what each column is** — numeric, grouping or time axis — without you
   telling it
3. **Draw publication-ready figures** — line / bar / scatter / heatmap / box plot,
   with fonts, sizes and colours preset to journal requirements
4. **Export in one click** — high-resolution PNG, vector SVG, and the **matching
   Python source code** so you can tweak it later"""),
    "empty_local": ("> 全部在本机运行，数据不会上传到任何服务器。",
                    "> Everything runs on your own machine. Nothing is uploaded anywhere."),
    "sample_source": ("示例数据（内置）", "Built-in sample data"),
    "sample_note": ("当前显示的是内置示例数据，上传自己的文件后会自动替换。",
                     "This is the built-in sample dataset; upload a file to replace it."),
    "empty_hint": ("第一次使用？左侧有「先用示例数据试试」按钮，不用准备文件就能先看效果。",
                   "First time here? Use “Try the built-in sample data” on the left — "
                   "no file needed."),
    "read_failed": ("读取文件失败：{err}", "Failed to read the file: {err}"),
    "clean_empty": ("清洗之后没有数据了。请检查上传的文件，或把缺失值处理方式改成「保留」。",
                    "No data left after cleaning. Check the file, or switch the "
                    "missing-value handling back to “Keep”."),
    "data_source": ("**数据来源：** `{name}`", "**Data source:** `{name}`"),
    "preview_title": ("数据预览", "Data preview"),
    "roles_title": ("列识别结果", "Detected column roles"),
    "clean_title": ("清洗做了什么", "What the cleaning did"),
    "clean_shape": ("行数 {a} → **{b}**，列数 {c} → **{d}**",
                    "Rows {a} → **{b}**, columns {c} → **{d}**"),
    "clean_noop": ("数据本来就很干净，没有做删改。",
                   "The data was already clean — nothing was changed."),
    "preview_rows": ("共 {n} 行，上面只显示前 {m} 行。",
                     "{n} rows in total; showing the first {m}."),
    "chart_failed": ("出图失败：{err}", "Could not draw the chart: {err}"),
    "chart_failed_hint": ("常见原因：所选的列不适合这种图（比如散点图需要两个数值列）。",
                          "Common cause: the selected columns do not suit this chart "
                          "(a scatter plot needs two numeric columns)."),
    "current_config": ("当前配置：{summary}", "Current settings: {summary}"),
    "font_info": ("字体：{latin}{cjk} ｜ 配色：{palette}",
                  "Font: {latin}{cjk} | Palette: {palette}"),
    "cjk_suffix": (" + {cjk}", " + {cjk}"),

    # ---------------- 列选择 ----------------
    "pick_x": ("X 轴", "X axis"),
    "pick_ys": ("Y 轴（可多选）", "Y axis (multi-select)"),
    "pick_y": ("Y 轴", "Y axis"),
    "pick_group": ("分组列（可选）", "Grouping column (optional)"),
    "pick_group_color": ("分组列（可选，用不同颜色区分）",
                         "Grouping column (optional, colour-coded)"),
    "no_group": ("（不分组）", "(no grouping)"),
    "pick_agg": ("聚合方式", "Aggregation"),
    "pick_error": ("误差棒", "Error bars"),
    "pick_x_var": ("X 轴（自变量）", "X axis (independent variable)"),
    "pick_y_var": ("Y 轴（因变量）", "Y axis (dependent variable)"),
    "pick_trend": ("显示线性趋势线与 R²", "Show linear trend line and R²"),
    "pick_stat": ("要统计的数值列", "Numeric column to summarise"),
    "pick_jitter": ("叠加原始数据点", "Overlay the raw points"),
    "pick_notch": ("缺口箱线图（显示中位数置信区间）",
                   "Notched box plot (shows a CI for the median)"),
    "pick_heat_cols": ("选择要计算相关性的数值列（至少 2 个）",
                        "Numeric columns for the correlation matrix (at least 2)"),
    "pick_corr": ("相关系数类型", "Correlation coefficient"),
    "pick_heat_row": ("分组列（热图的行）", "Grouping column (heatmap rows)"),
    "pick_heat_col": ("列（热图的列）", "Column (heatmap columns)"),
    "pick_heat_val": ("数值列（热图的值）", "Numeric column (heatmap values)"),
    "heat_kind": ("热图类型", "Heatmap type"),
    "heat_corr": ("相关性矩阵", "Correlation matrix"),
    "heat_pivot": ("分组均值热图", "Grouped mean heatmap"),
    "corr_pearson": ("Pearson（线性）", "Pearson (linear)"),
    "corr_spearman": ("Spearman（单调）", "Spearman (monotonic)"),
    "warn_corr_cols": ("相关性矩阵至少需要 2 个数值列。",
                       "A correlation matrix needs at least two numeric columns."),
    "warn_heat_group": ("分组均值热图需要一个分组列，但当前数据里没找到明显的分组列。",
                         "A grouped mean heatmap needs a grouping column, but none was "
                         "detected in this data."),

    # ---------------- 导出 ----------------
    "export_title": ("一键导出", "Export"),
    "export_intro": ("导出的图已按投稿标准预设好字体、字号、配色与坐标轴格式。",
                     "Exported figures already follow common submission standards for "
                     "fonts, sizes, colours and axis formatting."),
    "export_png": ("PNG（{dpi} DPI）", "PNG ({dpi} DPI)"),
    "export_png600": ("PNG（600 DPI 超高清）", "PNG (600 DPI, extra sharp)"),
    "export_svg": ("SVG（矢量图）", "SVG (vector)"),
    "export_csv": ("原始数据 CSV", "Source data (CSV)"),
    "export_py": ("Python 源码", "Python source code"),
    "export_zip": ("全部打包 ZIP", "Everything as a ZIP"),
    "export_source_title": ("生成的 Python 源码", "Generated Python source"),
    "export_source_hint": ("这段源码可以单独运行，也可以拿去改字体、改配色、改标注。"
                            "把「数据.csv」和它放在同一个文件夹即可。",
                            "This script runs on its own and is where you go to change "
                            "fonts, colours or annotations. Keep “数据.csv” "
                            "in the same folder."),
    "export_checklist": ("导出前请确认", "Before you submit, check"),
    "export_checklist_body": (
        """- 期刊对**分辨率**有要求：多数要求 ≥ 300 DPI，本工具默认 300，高清选 600。
- 期刊对**字体**有要求：多数只接受 Times New Roman / Arial / Helvetica，投稿前留意是否要改。
- 期刊对**图片尺寸**有要求：单栏约 85mm、双栏约 180mm，请在「出版样式」里选对应的画布尺寸。
- 部分期刊要求**坐标轴不要网格线**，在「更多样式选项」里可以关掉。""",
        """- Journals have a **resolution** requirement: most ask for ≥ 300 DPI.
  This tool defaults to 300; pick 600 for print-quality.
- Journals often accept only **specific fonts** (Times New Roman / Arial / Helvetica) —
  check before submitting.
- Journals specify **figure width**: about 85 mm for a single column, 180 mm for double.
  Choose the matching canvas size under “Publication style”.
- Some journals **forbid grid lines** — turn them off under “More style options”."""),

    # ---------------- 数据读取 ----------------
    "err_excel_open": ("无法打开这个 Excel 文件（.xlsx）：{err}",
                       "Could not open this Excel file (.xlsx): {err}"),
    "err_xls_open": ("无法打开这个旧版 Excel 文件（.xls）。请用 Excel 另存为 .xlsx 后再上传，"
                     "或先在离线依赖中安装 xlrd。原始错误：{err}",
                     "Could not open this legacy Excel file (.xls). Re-save it as .xlsx "
                     "and upload that, or install xlrd into the offline dependencies. "
                     "Original error: {err}"),
    "err_unsupported": ("只支持 .csv / .xlsx / .xls 三种格式，请把表格另存为这三种之一再上传。",
                        "Only .csv / .xlsx / .xls are supported. Please save the sheet "
                        "as one of those and upload it again."),
    "err_csv_parse": ("CSV 解析失败：{err}", "Could not parse the CSV: {err}"),
    "err_deps_not_ready": ("依赖尚未就位", "The required components are not ready yet"),
    "err_python_low": ("需要 Python 3.9 或更高版本", "Python 3.9 or newer is required"),
    "err_launch_failed": ("启动失败：{detail}", "Failed to start: {detail}"),
    "err_unknown_chart": ("未知图表类型：{v}", "Unknown chart type: {v}"),
    "err_no_figure": ("生成的代码没有产出 figure，请检查列选择。",
                      "The generated code produced no figure — check the selected columns."),
    "log_pip_start_fail": ("启动 pip 失败：{err}", "Failed to start pip: {err}"),
    "log_pip_rc": ("[{tag}] pip 退出码 {rc}", "[{tag}] pip exit code {rc}"),
    "log_tag_offline": ("离线", "offline"),
    "log_tag_online": ("联网", "online"),
    "log_strip_msg": ("已清理 {n} 个 pip 生成的启动器（.exe）——本工具不需要它们",
                      "Removed {n} pip-generated launchers (.exe) — this tool never uses them"),
    "log_browser_opened": ("已打开浏览器：{url}", "Opened the browser: {url}"),
    "log_missing_script": ("缺少脚本：{name}", "Missing script: {name}"),
    "log_rc": ("退出码 {rc}：{detail}", "exit code {rc}: {detail}"),
    "log_no_shortcut": ("快捷方式未生成：{detail}", "The shortcut was not created: {detail}"),
    "guide_html_missing": ("<h1>引导页缺失</h1><p>{err}</p>",
                           "<h1>The guide page is missing</h1><p>{err}</p>"),
    "note_excel_sheets": ("工作簿含 {n} 个工作表，已自动读取第一个：{name}",
                          "The workbook has {n} sheets; the first one was read: {name}"),
    "note_excel_blank": ("已跳过 Excel 里的空白行与全空列",
                         "Blank rows and entirely empty columns were skipped"),
    "note_xls_first": ("已读取 .xls 的第一个工作表", "Read the first sheet of the .xls file"),
    "note_encoding": ("文件不是 UTF-8 编码，已按 {enc} 读取（中文未乱码）",
                       "The file was not UTF-8; it was read as {enc} "
                       "(Chinese text is intact)"),

    # ---------------- 数据清洗 ----------------
    "clean_note_names": ("整理了 {n} 个列名（去空白/去换行/去重）",
                         "Tidied {n} column names (trimmed whitespace, removed line "
                         "breaks, de-duplicated)"),
    "clean_note_dup": ("删除了 {n} 行完全重复的数据",
                       "Removed {n} completely duplicated rows"),
    "clean_note_numeric": ("自动识别出 {n} 个数值列：{cols}",
                           "Detected {n} numeric columns: {cols}"),
    "clean_note_drop_missing": ("按你的选择，删除了含缺失值的行",
                                 "Rows with missing values were dropped, as you chose"),
    "clean_note_fill": ("按你的选择，缺失值已填充（数值列用均值，文本列用「缺失」）",
                        "Missing values were filled in, as you chose "
                        "(mean for numeric columns, “missing” for text columns)"),
    "clean_note_fill_group": ("按你的选择，缺失值已填充"
                              "（数值列用「{g}」组内均值，文本列用「缺失」）",
                              "Missing values were filled in, as you chose "
                              "(group mean within “{g}” for numeric columns, "
                              "“missing” for text columns)"),
    "clean_note_coerced": ("{n} 个原始值无法识别为数字，已按缺失处理（列：{cols}）",
                            "{n} original values could not be read as numbers and were "
                            "treated as missing (columns: {cols})"),
    "clean_note_inf": ("移除了 {n} 个无穷大（±inf）值",
                       "Removed {n} infinite (±inf) values"),
    "clean_note_more": ("……", "..."),

    # ---------------- 列角色与列清单 ----------------
    "col_fallback": ("列{n}", "Column {n}"),
    "fill_placeholder": ("缺失", "missing"),
    "role_numeric": ("数值列", "Numeric"),
    "role_group": ("分组列", "Grouping"),
    "role_time": ("时间列", "Time"),
    "role_categorical": ("分类列", "Categorical"),
    "role_text": ("文本列", "Text"),
    "sum_col_name": ("列名", "Column"),
    "sum_col_type": ("类型", "Type"),
    "sum_col_role": ("识别角色", "Detected role"),
    "sum_missing": ("缺失", "Missing"),
    "sum_missing_rate": ("缺失率", "Missing %"),
    "sum_unique": ("唯一值", "Unique values"),

    # ---------------- 生成的源码 ----------------
    "gen_header": ("{chart} —— 由「实验数据可视化工具」自动生成，可直接修改本文件调整图形。",
                   "{chart} — auto-generated by the Experimental Data Visualization "
                   "Tool. Edit this file to adjust the figure."),
    "gen_chart_line": ("折线图", "Line chart"),
    "gen_chart_bar": ("柱状图", "Bar chart"),
    "gen_chart_scatter": ("散点图", "Scatter plot"),
    "gen_chart_heatmap": ("热图", "Heatmap"),
    "gen_chart_box": ("箱线图", "Box plot"),
    "gen_needs_cols": ("需要的数据列：{cols}", "Required columns: {cols}"),
    "gen_source_of": ("数据来源：{src}", "Data source: {src}"),
    "gen_embedded": ("数据已内嵌在下方脚本中，可直接运行。",
                     "The data is embedded in this script, so it runs as-is."),
    "gen_err_corr_cols": ("相关性热图至少需要两个数值列",
                          "A correlation heatmap needs at least two numeric columns"),
    "gen_err_pivot_group": ("分组均值热图需要选择一个分组列",
                            "A pivot heatmap needs a grouping column"),
    "gen_corr_label": ("相关系数", "Correlation coefficient"),
    # 括号要跟着界面语言走：中文用全角，英文用半角。
    # 英文界面下导出中文全角括号，看起来就像半成品。
    "gen_corr_suffix": ("（{m}）", " ({m})"),
    "gen_pivot_cbar": ("{agg}（{y}）", "{agg} of {y}"),
    "gen_export_section": ("导出", "Export"),

    # ---------------- 图表摘要 ----------------
    "sum_chart_type": ("图表类型：{v}", "Chart type: {v}"),
    "sum_corr": ("相关系数矩阵（{method}），列：{cols}",
                 "Correlation matrix ({method}), columns: {cols}"),
    "sum_pivot": ("分组均值热图：行={row}，列={col}，值={val}（{agg}）",
                  "Grouped mean heatmap: rows={row}, columns={col}, values={val} ({agg})"),
    "sum_xy": ("X={x}，Y={y}", "X={x}, Y={y}"),
    "sum_y": ("Y={y}", "Y={y}"),
    "sum_group": ("分组={g}", "Grouping={g}"),
    "sum_agg": ("聚合={agg}，误差={err}", "Aggregation={agg}, error bars={err}"),
    "corr_pearson_short": ("pearson", "Pearson"),
    "corr_spearman_short": ("spearman", "Spearman"),

    # ---------------- 启动器 / 引导 ----------------
    "guide_installing": ("正在安装依赖，请稍候……", "Installing components, please wait……"),
    "guide_shortcut_ok": ("已创建桌面快捷方式：{path}",
                          "Desktop shortcut created: {path}"),
    "guide_shortcut_fail": ("快捷方式创建失败：{detail}",
                             "Could not create the shortcut: {detail}"),
    "guide_running_msg": ("已启动： {url}", "Started: {url}"),

    # ---------------- 启动器日志 ----------------
    "log_sep": ("=" * 60, "=" * 60),
    "log_launcher": ("启动器 v{ver} · 模式={mode} · 目录={dir} · 权限={perm}",
                     "Launcher v{ver} · mode={mode} · dir={dir} · platform={perm}"),
    "log_mode_first": ("first-run", "first-run"),
    "log_mode_silent": ("silent", "silent"),
    "log_perm_nt": ("nt", "Windows"),
    "log_perm_posix": ("posix", "POSIX"),
    "log_guide_start": ("首次启动引导开始", "First-run guide started"),
    "log_python": ("Python {v} @ {exe}", "Python {v} @ {exe}"),
    "log_python_low": ("Python 版本过低", "Python version is too old"),
    "log_deps_ready": ("依赖已就位：{v}", "Dependencies ready: {v}"),
    "log_deps_missing": ("依赖缺失：{v}", "Dependencies missing: {v}"),
    "log_deps_need": ("依赖尚未安装，且包内没有离线安装包",
                      "Dependencies are missing and no offline wheels are bundled"),
    "log_guide_url": ("引导页已启动：{url}", "Guide page started: {url}"),
    "log_guide_open_fail": ("打开引导页失败：{err}；请手动访问 {url}",
                             "Could not open the guide page: {err}; open {url} manually"),
    "log_guide_manual": ("请在浏览器中打开：{url}", "Please open this in your browser: {url}"),
    "log_install_ok": ("依赖安装结束：成功", "Dependency install finished: success"),
    "log_install_fail": ("依赖安装结束：失败", "Dependency install finished: failure"),
    "log_strip_exe": ("清理了 {n} 个 .exe 启动器", "Removed {n} generated .exe launchers"),
    "log_app_up": ("streamlit 已拉起，端口 {port}，等待就绪……",
                   "streamlit started on port {port}, waiting for it to be ready……"),
    "log_app_ready": ("检测到端口 {port} 就绪", "Port {port} is ready"),
    "log_app_exited": ("streamlit 进程已退出（退出码 {code}）。日志：{log}",
                       "The streamlit process exited (code {code}). Log: {log}"),
    "log_app_timeout": ("等待超过 {n} 秒仍未就绪", "Still not ready after {n} seconds"),
    "log_app_running": ("检测到已在运行（端口 {port}），直接打开浏览器",
                        "Already running on port {port}; opening the browser"),
    "log_app_started": ("应用已启动，地址 {url}", "Application started at {url}"),
    "log_open_fail": ("打开浏览器失败：{err}；请手动访问 {url}",
                      "Could not open the browser: {err}; open {url} manually"),
    "log_shortcut_ok": ("桌面快捷方式已创建：{path}", "Desktop shortcut created: {path}"),
    "log_shortcut_fail": ("桌面快捷方式创建失败：{detail}",
                           "Could not create the desktop shortcut: {detail}"),
    "log_silent_start": ("静默模式启动（桌面快捷方式）",
                         "Silent start (desktop shortcut)"),
    "log_silent_fail": ("静默启动失败：{detail}",
                        "Silent start failed: {detail}"),
    "log_boot_page_fail": ("启动中页面起不来：{err}；改为直接打开应用",
                           "Could not start the progress page: {err}; "
                           "will open the application directly"),
    "log_boot_open_fail": ("启动中页面打不开：{err}", "Could not open the progress page: {err}"),
    "log_first_done": ("首次引导已完成，直接启动应用",
                       "First-run guide already completed; starting directly"),
    "log_dep_list": ("依赖清单：{name}", "Dependency manifest: {name}"),
    "log_found_wheels": ("发现离线安装包：{path}", "Found offline wheels: {path}"),
    "log_offline_fail": ("离线安装未成功，改为联网安装（清华镜像）……",
                         "Offline install failed; falling back to the online mirror……"),
    "log_no_wheels": ("未找到离线安装包，改为联网安装（清华镜像）……",
                      "No offline wheels found; falling back to the online mirror……"),
    # 版本范围不写死在这里 —— 由 launcher 把「实际预置了哪些版本」传进来。
    # （写死的话，改了锁文件覆盖范围，这句话就开始说谎。）
    "log_no_exact_lock": ("当前 Python 版本没有对应的精确依赖清单（离线依赖只预置了 "
                          "{v}），改为联网安装（清华镜像）……",
                          "There is no exact dependency lock for this Python version "
                          "(offline bundles cover {v} only); "
                          "falling back to the online mirror……"),
    "log_no_install": ("没有离线安装包，且不允许联网安装。",
                       "No offline wheels and online installation is not allowed."),
    "log_install_err": ("安装过程出错：{err}", "Install failed: {err}"),

    # ---------------- 快捷方式 ----------------
    "shortcut_name": ("实验数据可视化工具", "Data Visualization Tool"),

    # ---------------- 启动中页面（静默模式）----------------
    # 桌面快捷方式走 pythonw，没有控制台窗口。这几行是用户双击后**唯一**能看到的东西，
    # 所以必须说清楚「在做什么、大概要多久」，否则用户只会以为双击没反应。
    "boot_title": ("实验数据可视化工具", "Data Visualization Tool"),
    "boot_sub": ("正在启动", "Starting"),
    "boot_starting": ("正在启动，请稍候……", "Starting, please wait……"),
    "boot_wait_hint": ("首次启动需要准备依赖，可能要 20 秒左右；请不要关闭这个页面。",
                       "The first launch prepares the dependencies and may take about "
                       "20 seconds. Please do not close this page."),
    "boot_ready": ("启动完成，正在打开……", "Ready — opening……"),
    "boot_failed": ("启动失败", "Startup failed"),
    "boot_failed_hint": ("详细信息在 logs\\launcher.log 里。可以关掉这个页面，"
                         "双击「启动.cmd」再试一次。",
                         "Details are in logs\\launcher.log. You can close this page and "
                         "double-click 启动.cmd to try again."),
    "boot_open": ("手动打开应用", "Open the application"),
    "boot_foot": ("这个页面会在应用打开后自动消失。", "This page closes itself once the app opens."),
}


# ---------------------------------------------------------------------------
# 选项类文案：id -> (中文, English)
#
# 这些 id 是**稳定标识**（写进配置、文件名、日志），显示名随语言变。
# 好处：切换语言不会改变已生成文件的名字，也不会让旧配置失效。
# ---------------------------------------------------------------------------
CHART_LABELS = {
    "line": ("折线图", "Line chart"),
    "bar": ("柱状图", "Bar chart"),
    "scatter": ("散点图", "Scatter plot"),
    "heatmap": ("热图", "Heatmap"),
    "box": ("箱线图", "Box plot"),
}

AGG_LABELS = {
    "mean": ("平均值", "Mean"),
    "median": ("中位数", "Median"),
    "sum": ("总和", "Sum"),
    "count": ("计数", "Count"),
}

ERROR_LABELS = {
    "sd": ("标准差 SD", "SD"),
    "sem": ("标准误 SEM", "SEM"),
    "none": ("不显示误差", "No error bars"),
}

PALETTE_LABELS = {
    "nature": ("期刊彩色（Nature 系）", "Journal colours (Nature style)"),
    "science": ("期刊彩色（Science 系）", "Journal colours (Science style)"),
    "nejm": ("期刊彩色（NEJM 系）", "Journal colours (NEJM style)"),
    "okabe_ito": ("色盲友好（Okabe-Ito）", "Colour-blind safe (Okabe-Ito)"),
    "grayscale": ("灰度印刷安全", "Greyscale, print safe"),
    "contrast": ("高对比蓝红", "High contrast blue/red"),
}

SIZE_LABELS = {
    "final": ("期刊终稿（紧凑 5-8pt）", "Journal final (compact, 5-8 pt)"),
    "standard": ("常规（推荐 8-10pt）", "Standard (recommended, 8-10 pt)"),
    "presentation": ("演示汇报（12-14pt）", "Presentation (12-14 pt)"),
}

FONT_LABELS = {
    "sans": ("期刊无衬线（Arial/Helvetica）", "Journal sans-serif (Arial/Helvetica)"),
    "serif": ("期刊衬线（Times New Roman）", "Journal serif (Times New Roman)"),
    "mono": ("等宽（Consolas）", "Monospace (Consolas)"),
}

CANVAS_LABELS = {
    "single": ("期刊单栏（85mm）", "Journal single column (85 mm)"),
    "double": ("期刊双栏（180mm）", "Journal double column (180 mm)"),
    "wide": ("PPT 宽屏（16:9）", "Presentation widescreen (16:9)"),
    "square": ("方形（1:1）", "Square (1:1)"),
}


def label_of(row, lang: str = DEFAULT_LANG) -> str:
    """(zh, en) 元组 -> 当前语言的显示名。"""
    idx = _INDEX.get(lang)
    if idx is None:
        idx = _EN if lang.startswith("en") else _ZH
    return row[idx] if idx < len(row) else row[-1]


def options(mapping: dict, lang: str = DEFAULT_LANG) -> list:
    """{id: (zh, en)} -> 当前语言下的显示名列表（保持 dict 的顺序）。"""
    return [label_of(v, lang) for v in mapping.values()]


def reverse(mapping: dict, lang: str = DEFAULT_LANG) -> dict:
    """{id: (zh, en)} -> {当前语言的显示名: id}，用于把用户选的值换回 id。"""
    return {label_of(v, lang): k for k, v in mapping.items()}


# ---------------------------------------------------------------------------
# 取文案
# ---------------------------------------------------------------------------
_INDEX = {"zh": _ZH, "en": _EN}


def tr(key: str, lang: str = DEFAULT_LANG, **kwargs) -> str:
    """按语言取文案，并做占位符替换。"""
    row = STRINGS.get(key)
    if row is None:
        # 缺 key 是**开发错误**，不能静默吞掉
        raise KeyError(f"i18n: 缺少文案 key —— {key!r}")
    idx = _INDEX.get(lang)
    if idx is None:
        idx = _EN if lang.startswith("en") else _ZH
    text = row[idx] if idx < len(row) else row[-1]
    if kwargs:
        try:
            return text.format(**kwargs)
        except KeyError as exc:
            raise KeyError(f"i18n: 文案 {key!r} 缺少占位符 {exc}") from exc
    return text


def detect_lang() -> str:
    """
    猜系统语言：中文系统给中文，其余给英文。

    Windows 读 GetUserDefaultUILanguage（0x0804 = 简体中文），
    POSIX 读 LC_ALL / LC_MESSAGES / LANG。
    """
    if os.name == "nt":
        try:
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if lid in (0x0804, 0x1004, 0x0404, 0x0C04, 0x1404):
                return "zh"
            return "en"
        except Exception:
            return DEFAULT_LANG
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "")
        if val:
            low = val.lower()
            if low.startswith("zh"):
                return "zh"
            if low and low not in ("c", "posix"):
                return "en"
    try:
        code = locale.getdefaultlocale()[0] or ""
    except Exception:
        code = ""
    return "zh" if code.lower().startswith("zh") else "en"


def check_completeness() -> list:
    """
    检查文案表完整性 —— 供测试调用。

    返回问题列表：
      - 两种语言长度不一致（加了新语言却忘了补文案）
      - 占位符集合不一致（中文写了 {a}，英文漏了 {a}）
    """
    problems = []
    for key, row in STRINGS.items():
        if len(row) != len(LANG_ORDER):
            problems.append(f"{key}: 文案数量 {len(row)} != 语言数 {len(LANG_ORDER)}")
            continue
        for a, b in zip(row[:-1], row[1:]):
            pa = set(_placeholders(a))
            pb = set(_placeholders(b))
            if pa != pb:
                problems.append(
                    f"{key}: 占位符不一致 {sorted(pa)} vs {sorted(pb)}")
    return problems


def _placeholders(text: str) -> list:
    import re
    return re.findall(r"\{(\w+)\}", text)
