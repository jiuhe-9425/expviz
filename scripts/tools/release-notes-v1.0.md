# 实验数据可视化工具 v1.0

把实验原始数据（CSV / Excel）拖进去，直接得到可以投稿的学术图。
不用写代码、不用装服务器，**数据不出本机**。

## 下载

**`实验数据可视化工具-v1.0.zip`（约 345MB）** —— 挂在这个 Release 上的附件。

解压到任意位置，双击 `启动.cmd` 即可。
压缩包里已经带好了 Python 依赖 —— 本机有 Python 3.13 的话**解压即用**，什么都不用装。

## 它能做什么

- **清洗数据** —— 清理列名、识别数值列、处理缺失值、删除重复行；清洗动作**看得见**，不会悄悄改你的数据
- **认出列的角色** —— 哪些是数值列、哪些是分组列、哪些是时间轴，不用你手动指定
- **画学术标准图** —— 折线图 / 柱状图 / 散点图 / 热图 / 箱线图，字体字号配色按期刊要求预设
- **一键导出** —— 高清 PNG（300 / 600 DPI）、矢量 SVG、清洗后的 CSV，以及**对应的 Python 源码**

导出 PNG / SVG / 源码用的是**同一段生成的代码**，所以三者永远不会对不上。

## 四条硬性设计

| | |
|---|---|
| **完全独立** | 依赖装在软件自己的 `vendor/site-packages/`，不碰你电脑上的 Python |
| **零 `.exe`** | 纯 Python + Streamlit，不用打包工具，Defender 不会把它当可疑程序 |
| **数据不出本机** | 只监听 `127.0.0.1`，无遥测、无更新检查、无任何上传行为 |
| **不假设用户懂技术** | 没 Python 会有图文引导；全程不弹命令行窗口；界面中英双语，运行时随时切 |

## 兼容性

- **Windows**：需要 Python 3.11 / 3.12 / 3.13（3.9 / 3.10 / 3.14 会自动改走联网安装）
- **macOS / Linux**：`./start.sh`
- **Docker**：`docker compose up -d`（镜像已预装中文字体，917.9 MiB）

## 验证状态

- 交付包解压到空目录**真跑一遍**：依赖全部 import 成功
  （交付门禁断言的是 **zip 里的产物**，不是代码 —— 排除规则写错了在开发机上看不出来）
- 回归测试 111 项、端到端、双语化、启动脚本、容器同款（48 项）全过
- Docker 镜像由 GitHub Actions 每次推送自动重建并验收（本次 **success**）

---

# English

Drag your raw lab data (CSV / Excel) in and get publication-ready figures.
No code, no server, and **your data never leaves your machine**.

## Download

**`实验数据可视化工具-v1.0.zip` (≈ 345 MB)** — the asset attached to this release.

Unzip it anywhere and double-click `启动.cmd`. The Python dependencies are already
bundled, so on a machine with Python 3.13 it works straight after unzipping.

## What it does

- **Cleans** column names, numeric columns, missing values and duplicates — and shows you what it changed
- **Works out** which columns are numeric, which are groups, which are the time axis (no manual setup)
- **Draws** line / bar / scatter / heatmap / box plots with journal presets for font, size and palette
- **Exports** 300 / 600 DPI PNG, vector SVG, the cleaned CSV — **and the Python source that drew it**

The PNG, the SVG and the source come from **the same generated code**, so they can never disagree.

## Four hard rules

| | |
|---|---|
| **Fully self-contained** | dependencies live in the tool's own `vendor/site-packages/`; your Python is untouched |
| **Zero `.exe`** | pure Python + Streamlit, no packer — Windows Defender will not flag it |
| **Nothing leaves your machine** | listens on `127.0.0.1` only; no telemetry, no update checks, no uploads |
| **No programming knowledge assumed** | illustrated guide when Python is missing, no console windows, bilingual UI switchable at run time |

## Compatibility

- **Windows**: Python 3.11 / 3.12 / 3.13 (3.9 / 3.10 / 3.14 fall back to an online install)
- **macOS / Linux**: `./start.sh`
- **Docker**: `docker compose up -d` (CJK fonts preinstalled, 917.9 MiB)

## Verification

- The delivery archive is extracted into an empty directory and **actually run**:
  every dependency imports (the gate asserts the **artefact**, not the code)
- 111 regression assertions, end-to-end, bilingual, launcher and image-identical (48) checks all pass
- GitHub Actions rebuilds and re-verifies the Docker image on every push (this run: **success**)
