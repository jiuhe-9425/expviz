# 实验数据可视化工具 v1.0.2

把实验原始数据（CSV / Excel）拖进去，直接得到可以投稿的学术图。
不用写代码、不用装服务器，**数据不出本机**。

> 本版是 **v1.0.1 之后的修订版**：应用代码与 v1.0.1 **逐字节一致**，
> 变化集中在两份开发文档、图标容器编码，以及打包脚本里的一处版本号写死问题。

## 下载

**`expviz-v1.0.2.zip`（约 345 MB）** —— 挂在这个 Release 上的附件。

解压到任意位置，双击 `启动.cmd` 即可。
压缩包里已经带好了 Python 依赖 —— 本机有 Python 3.13 的话**解压即用**，什么都不用装。

**完整性校验（SHA256）**：`{{SHA256}}`

<!-- 下面的 SHA256 占位符由 scripts/tools/publish-release.ps1 用交付包的实际哈希自动填入，不要手写 -->

### 国内网络下载指引（直连不通时）

GitHub 的 Release 附件实际托管在 `release-assets.githubusercontent.com`，
这个域名在部分国内运营商网络会被 **DNS 污染**（解析到 `127.0.0.1` 或 `0.0.0.0`），
表现是「点下载没反应」「下载 0 字节」「连接超时」——
**这不是附件坏了**，是链路被指向了黑洞。

三种办法，按推荐顺序：

1. **换网络，或者用代理** —— 最稳，隐私上也没有额外顾虑。
   校园网 / 移动网络 / 手机热点之间换着试；或者给浏览器挂上代理再点下载。
2. **给下载链接加个加速前缀** —— 原始链接一个字都不用改，前面拼一个加速域名：

   ```
   原始：https://github.com/jiuhe-9425/expviz/releases/download/v1.0.2/expviz-v1.0.2.zip
   加速：https://gh-proxy.com/https://github.com/jiuhe-9425/expviz/releases/download/v1.0.2/expviz-v1.0.2.zip
   ```

   2026-12-24 实测能把本项目附件整个取回来（响应 200，`content-length` 与附件大小一致）
   的加速站：`https://gh-proxy.com/`、`https://ghproxy.net/`、
   `https://xsadwsd.kdns.fr/`、`https://fastgit.cc/`

   > ⚠️ 这些是**第三方公益服务**，流量会经过别人的服务器，时不时会失效或换域名。
   > 介意的话就用第 1 条。
3. **用多线程下载工具** —— 把上面的加速链接丢进 IDM / Motrix / 迅雷。

**下完请用上面的 SHA256 校验完整性** —— 加速站是中转方，理论上能看到、甚至改动传输内容。

## 本次更新了什么

| | |
|---|---|
| `docs/开发踩坑记录.md` | **+138 行** —— 补充踩坑条目与修订记录 |
| `docs/DEVELOPMENT-NOTES.md` | **+143 行** —— 同上（英文侧） |
| `assets/app.ico` | 容器编码刷新。**图像像素在 16/32/48/256 四个尺寸上逐一比对完全一致**，变的是 Pillow 的 ICO 容器编码版本，不是画面 |
| `打包.py` | 交付包版本号从写死的 `v1.0` 改成常量 `PKG_VERSION`（一个概念只能有一个来源） |
| `README.md` / `README.zh-CN.md` | 下载指针指向本版附件 |

**应用代码零变化** —— `app/`、`launcher.py`、`Dockerfile` 等一行未动。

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
- **Docker**：`docker compose up -d`（镜像已预装中文字体）

## 验证状态

- 交付包解压到空目录**真跑一遍**：依赖全部 import 成功
  （交付门禁断言的是 **包里的产物**，不是代码 —— 排除规则写错了在开发机上看不出来）
- 回归测试、双语化、启动脚本、容器同款检查全过
- Docker 镜像由 GitHub Actions 每次推送自动重建并验收（本次 **success**）

---

# English

Drag your raw lab data (CSV / Excel) in and get publication-ready figures.
No code, no server, and **your data never leaves your machine**.

> This is a **documentation patch on top of v1.0.1**: the application code is
> **byte-for-byte identical** to v1.0.1. The changes are two development
> documents, the icon container encoding, and one hardcoded version string
> in the packager.

## Download

**`expviz-v1.0.2.zip` (≈ 345 MB)** — the asset attached to this release.

Unzip it anywhere and double-click `启动.cmd`. The Python dependencies are already
bundled, so on a machine with Python 3.13 it works straight after unzipping.

**Integrity check (SHA256)**: `{{SHA256}}`

### If the download stalls (China network)

GitHub serves release assets from `release-assets.githubusercontent.com`, and on some
Chinese networks that domain is **DNS-poisoned** (resolved to `127.0.0.1` or `0.0.0.0`).
You get "the download button does nothing", "0 bytes", or a connection timeout —
**the file itself is fine**, the link is being pointed at a black hole.

Three ways out, best first:

1. **Change network, or use a proxy** — most reliable, least private-data involved.
2. **Put an accelerator prefix in front of the link** — the original URL stays
   byte-for-byte the same, you only prepend a domain:

   ```
   original:    https://github.com/jiuhe-9425/expviz/releases/download/v1.0.2/expviz-v1.0.2.zip
   accelerated: https://gh-proxy.com/https://github.com/jiuhe-9425/expviz/releases/download/v1.0.2/expviz-v1.0.2.zip
   ```

   On 2026-12-24 these were verified to serve this exact attachment
   (HTTP 200, `content-length` matching the asset): `https://gh-proxy.com/`,
   `https://ghproxy.net/`, `https://xsadwsd.kdns.fr/`, `https://fastgit.cc/`

   > ⚠️ These are **third-party public services** — traffic passes through someone
   > else's server, and they go down or change domain from time to time.
3. **Use a multi-threaded downloader** — feed the accelerated link to IDM / Motrix / Thunder.

**Check the file once it is down** — an accelerator is a relay and can read, or even
alter, what it passes on. Compare against the SHA256 above.

## What changed in this release

| | |
|---|---|
| `docs/开发踩坑记录.md` | **+138 lines** — additional pitfall entries and revision log |
| `docs/DEVELOPMENT-NOTES.md` | **+143 lines** — the same, English side |
| `assets/app.ico` | Container encoding refreshed. **Pixels compared at 16/32/48/256 are identical**; only Pillow's ICO container encoding changed, not the picture |
| `打包.py` | The package version is now a `PKG_VERSION` constant instead of a hardcoded `v1.0` (one concept, one source) |
| `README.md` / `README.zh-CN.md` | Download pointers now point at this release's asset |

**Zero application-code changes** — `app/`, `launcher.py` and `Dockerfile` are untouched.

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
- **Docker**: `docker compose up -d` (CJK fonts preinstalled)

## Verification

- The delivery archive is extracted into an empty directory and **actually run**:
  every dependency imports (the gate asserts the **artefact**, not the code)
- Regression, bilingual, launcher and image-identical checks all pass
- GitHub Actions rebuilds and re-verifies the Docker image on every push (this run: **success**)
