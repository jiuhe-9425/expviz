# 参与贡献

感谢你愿意看看这个项目。它最初是为实验室里几位同学做的，后来才开源，
所以任何大小的贡献都欢迎 —— 改个错别字、加一种图、补一份翻译，
或者一条写清楚了「我这台机器上就是不行」的反馈。

**[English version](CONTRIBUTING.md)**

---

## 开始之前

### 1. 先读开发踩坑记录

[`docs/开发踩坑记录.md`](docs/开发踩坑记录.md)（英文版
[`docs/DEVELOPMENT-NOTES.md`](docs/DEVELOPMENT-NOTES.md)）记录的是开发这个工具时
**真实踩到**的坑，每条都写成「现象 → 真因 → 解法 → 怎么自证」。
绝大多数不是框架的 bug，而是 **Windows 的默认行为** 和 **两个版本之间的语义差异**，
换台机器照样适用 —— 自己再踩一遍很贵。

尤其这三条，不看一定会踩：

- **测试必须跑在交付依赖上**（`vendor\site-packages`），不能跑在开发机环境里。
- **`.cmd` / `.vbs` 必须是纯 ASCII + CRLF** —— cmd.exe 按 ANSI 代码页读批处理，
  一个中文字符就会把行边界解析错乱（`nor was unexpected at this time`）。
- **打包后必须解压到空目录再真跑一遍** —— 排除规则写错了在开发机上看不出来。

### 2. 搭环境

```bash
git clone <你的 fork 地址>
cd <仓库>
```

把离线依赖重新构建出来（wheel 和预置依赖树都不进 git）：

```powershell
python 打包.py --wheelhouse --deps
```

`--wheelhouse` 下载 wheel，`--deps` 把它装进 `vendor\site-packages\`
（按你本机的 Python 版本选对应的锁文件）。

> 目标目录名**必须含 `site-packages`**。Streamlit 靠这个字符串判断自己是不是
> 开发模式；少了它，Streamlit 会拒绝 `--server.port`，还会把 CORS 放宽成 `*`。

---

## 跑测试

```powershell
$env:PYTHONPATH = "vendor\site-packages"
$env:MPLBACKEND = "Agg"
$env:PYTHONIOENCODING = "utf-8"

python tests\smoke_test.py
python tests\ui_test.py
python tests\i18n_test.py
python tests\e2e_test.py
python tests\regression_test.py
python tests\cmd_launcher_test.py
python tests\gate_selftest.py
python tests\multipython_test.py --python "<3.11 的解释器>" --expect-lock
```

| 测试 | 覆盖什么 |
|---|---|
| `smoke_test.py` | 读数据 → 清洗 → 出图 → 导出 → 生成的源码能独立运行 |
| `ui_test.py` | Streamlit 界面、5 种图逐个切换、导出源码出现在页面上 |
| `i18n_test.py` | 双语层：key 完整性、占位符一致、英文输出不夹带中文 |
| `e2e_test.py` | 真进程：启动器、桌面快捷方式、引导页 API、状态文件 |
| `regression_test.py` | 每个已知缺陷一条断言（防止改回去） |
| `cmd_launcher_test.py` | 真跑 `启动.cmd`，有/无 `py` 启动器两种情况 |
| `gate_selftest.py` | 反向自测：确认交付门禁该红的时候真的会红 |
| `multipython_test.py` | 在别的 Python 版本上真跑离线安装 + 出图 |

`e2e_test.py` 会真的拉起 Streamlit、真的建桌面快捷方式，Windows 上需要登录的桌面会话。
`gate_selftest.py` 要重打一遍 326MB 的包，比较慢，跑之前先确认 `dist\` 里有交付包。

**改了对 Python 版本敏感的代码（语法、依赖、wheel），必须跑 `multipython_test.py`。**
交付包对外承诺支持 3.11–3.13，开发机只有一个解释器时，
「3.11 上能不能起来」这种问题只有多解释器验证能发现
（已经因此抓出过 `theme.py` 的 f-string 语法错误）。

---

## 几条硬规矩

### 业务代码里不许写死文案

所有面向用户的文字都走 `app/i18n.py`：

```python
st.caption(i18n.tr("preview_rows", lang, n=len(cleaned), m=200))
```

加一种语言 = 把 `(zh, en)` 元组扩成 `(zh, en, xx)`，再把语言加进
`LANG_NAMES` / `LANG_ORDER`。`tests/i18n_test.py` 会检查各语言的 key 集合和
占位符集合是否一致 —— 漏翻一条会当场挂掉，而不是在某个页面露出半截中文。

首次引导页（`guide/index.html`）有自己的一份字典，因为它必须能在完全没有
服务器、直接从磁盘打开的情况下工作。

### 选项 id 不能改

显示名可以随语言变，**id 不能变**。`nature`、`standard`、`sans`、`single` 这些
是写进配置文件和生成源码的。改显示名随便改，别改 id。

### 导出文件名保持 ASCII

`line_chart.png`、`data.csv`。非 ASCII 文件名在某些文件系统上会出问题，
和用别的系统的合作者交换文件时也麻烦。

### 生成的源码是唯一真相

图表是**先生成一段独立可运行的 Python 源码，再执行这段源码**画出来的，
不是直接画的 —— 这就是为什么导出的 PNG / SVG / `.py` 永远不会互相矛盾。
请保持这个设计：加新图型时，写一个返回源码的 `_code_xxx()`，注册进 `_GENERATORS`。

### 不要破坏那四条硬性要求

1. **完全独立** —— 绝不能装进用户的 Python 或 `site-packages`。
2. **零 .exe** —— 用 `python -m streamlit` 调用，装完把 console-script 启动器删掉。
   交付门禁会断言压缩包里没有 `.exe`。
3. **数据不出本机** —— 绑 `127.0.0.1`，不遥测、不上传。
4. **不弹窗口** —— Windows 下子进程加 `CREATE_NO_WINDOW`，快捷方式指向 `pythonw.exe`。

---

## 加一种新图表

1. 在 `app\viz.py` 里写 `_code_xxx(df, spec, style)`，返回 *(源码, 说明)*。
   源码必须只依赖 matplotlib / numpy / pandas，能脱离本项目单独运行。
2. 注册进 `_GENERATORS`。
3. 在 `app\i18n.py` 的 `CHART_LABELS` 里加上中英文显示名。
4. 在 `EXPORT_FILENAMES` 里加上导出文件名 —— ASCII。
5. 在 `tests\smoke_test.py` 和 `tests\ui_test.py` 里补上覆盖。
6. 在 `app\main.py` 的 `pick_columns()` 里补上对应的列选择控件。

## 加一种语言

1. 把 `app\i18n.py` 里每个元组扩成 `(zh, en, xx)`。
2. 在 `LANG_NAMES` 和 `LANG_ORDER` 里加上这个语言。
3. 补齐选项类映射：`CHART_LABELS`、`AGG_LABELS`、`ERROR_LABELS`、`PALETTE_LABELS`、
   `SIZE_LABELS`、`FONT_LABELS`、`CANVAS_LABELS`。
4. 同步改 `guide/index.html` —— 引导页有自己的一份 `I18N` 字典。
5. 跑 `python tests\i18n_test.py`，它会把漏掉的 key 全列出来。

## 翻译文档

`docs\DEVELOPMENT-NOTES.md` 是 `docs\开发踩坑记录.md` 的英文版，
两者要同步 —— 加了一条记录，就两条都加。

---

## 反馈 Bug

请附上：

- **你做了什么**、**你期望发生什么**。
- **实际发生了什么**，请把报错原文贴全。
- 如果和启动器有关，请附上 **`logs\launcher.log` 的内容** ——
  它记录了每一次状态变化，通常足够定位原因。
- 你的 **Python 版本**（`python --version`）和 **Windows 版本**。

如果是图形显示问题，一张截图帮助很大。

---

## Pull Request

- 一个 PR 只做一件事。
- 描述里写清楚改了什么、为什么改；有 issue 就链上。
- 上面的测试脚本都要通过。
- 动过打包相关的，请先跑 `python 打包.py --all`，
  **把 zip 解压到空目录再真跑一遍**之后再推。

---

## 发一个版本

0. **确认版权行**。`LICENSE` 目前是：

   ```
   Copyright (c) 2026 颜九禾
   ```

   将来如果项目转手或换维护人，把这一行改掉就行 ——
   但 MIT 正文**一个字都不要动**。许可证只有保持原版 MIT 文本才有效。

1. 重新打包并验证：

   ```powershell
   python 打包.py --all
   ```

   交付门禁必须通过。它会把 zip 解压到临时目录，用解压出来的那份依赖
   **真的 import 一遍** —— 门禁报红就不要发。

2. 把 `dist\实验数据可视化工具-v1.0.zip` 解压到一个空目录，**手动再跑一遍**。

3. 把压缩包作为 **GitHub Release 的附件**上传（别提交进 git —— 它有 326MB，
   而且是构建产物）。

4. 更新 `launcher.py`、`app\main.py`、`打包.py` 里的版本号，然后打 tag。

### 没装 Git 也能发布

`scripts\tools\github-oneclick.ps1` 走 GitHub API 发布，**不需要装 Git**：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tools\github-oneclick.ps1
```

它会打开 token 生成页、从剪贴板读 token、建仓库（**私有**）、
上传所有 `.gitignore` 允许的文件，并逐个回读比对字节。
传完记得去 *Settings → General → Danger Zone → Change visibility* 改成 **Public**，
然后把 token 删掉。

装了 Git 的话，`git init` / `git add` / `git commit` / `git push` 也完全一样。

---

## 许可证

贡献内容以 [MIT 许可证](LICENSE) 授权。
