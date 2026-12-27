# 实验数据可视化工具

**[English README](README.md)**

一个装在自己电脑上的实验数据作图工具。把实验原始数据（CSV 或 Excel）拖进去，
就能得到可以直接投稿的学术图 —— 不用写代码，不用装服务器，数据不出本机。

- **全程本地运行**，数据不会上传到任何服务器。
- **全程不生成任何 `.exe`**，纯 Python + Streamlit，不走 PyInstaller 之类的打包，
  Windows Defender 不会把它当可疑程序。
- **界面中英双语**，运行时随时切换，一份代码同时服务组内同学和外部用户。
- **自带离线依赖**，没网的实验室机器也能用。

**作者** · 颜九禾 · [MIT 许可证](LICENSE)

---

## 目录

- [它能做什么](#它能做什么)
- [怎么获取](#怎么获取)
- [三步上手（Windows）](#三步上手windows)
- [Docker 方式](#docker-方式)
- [导出与投稿](#导出与投稿)
- [四条硬性设计](#四条硬性设计)
- [常见问题](#常见问题)
- [文件结构](#文件结构)
- [给开发者](#给开发者)
- [许可证](#许可证)

---

## 它能做什么

把实验原始数据（CSV 或 Excel）拖进去，程序会自动完成：

1. **清洗数据** —— 清理列名、识别数值列、处理缺失值、删除重复行。
   清洗动作**看得见**（会列出来），不会悄悄改你的数据。
2. **认出列的角色** —— 哪些是数值列、哪些是分组列、哪些是时间轴，**不用你手动指定**。
3. **画学术标准图** —— 折线图 / 柱状图 / 散点图 / 热图 / 箱线图，
   字体、字号、配色、坐标轴格式全部按期刊投稿要求预设。
4. **一键导出** —— 高清 PNG、矢量 SVG、清洗后的 CSV，以及**对应的 Python 源码**
   （方便你二次调整）。

内置五种图：**折线图**、**柱状图**、**散点图**、**热图**（相关系数矩阵 / 分组均值）、
**箱线图**。

### 双语，而且语言不会渗进你的文件

界面和首次引导页都是中英双语，语言是**运行时切换**的 —— 一份代码同时服务两边。

无论切到哪种语言，下面这些都保持不变：

- **选项的稳定 id**（`nature`、`science`、`final`、`sans`……）——
  切语言不会改变你配置里存的值。
- **导出文件名** —— 永远是 ASCII（`line_chart.png`、`data.csv`……），
  在任何文件系统上都安全，和国际合作者交换文件也不会乱码。

切到英文后，**导出的 Python 源码注释也会变成英文**，不会在代码里夹带中文。

---

## 怎么获取

### 方式一：下载发布压缩包（推荐）

到本仓库的 **Releases** 页面下载 `expviz-v1.0.2.zip`（约 345MB），
解压到任意位置，双击 `启动.cmd` 即可。

压缩包里已经带好了 Python 依赖 —— 本机有 Python 3.13 的话，**解压即用**，
什么都不用装。

#### 国内网络下载指引（直连不通时）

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
   单条跨境连接吃不满带宽，多线程通常能把速度拉高一个量级。

**下完请校验完整性** —— 加速站是中转方，理论上能看到、甚至改动传输内容。
本压缩包的 **SHA256** 写在 Release 说明里：

```
Windows（PowerShell）：Get-FileHash .\expviz-v1.0.2.zip -Algorithm SHA256
macOS / Linux：        shasum -a 256 expviz-v1.0.2.zip
```

> 实在拿不到这个 345MB 的大文件，README 里的「方式二」和 Docker 方式也走得通 ——
> 那两条路只需要仓库源码（很小），不需要这个带离线依赖的大压缩包。

### 方式二：直接从源码跑

```bash
git clone <本仓库地址>
cd <仓库>
pip install -r requirements.txt
python -m streamlit run app/main.py
```

这条路需要 Python 3.9+ 和一次联网安装。实验室机器如果没网，走方式一。

---

## 三步上手（Windows）

### 第 1 步：解压

把压缩包解压到**任意一个文件夹**（桌面就行）。

> 解压后第一层就应该能看到 `启动.cmd`。如果多套了一层文件夹，
> 把里层那个文件夹里的内容直接拖出来即可。

### 第 2 步：双击 `启动.cmd`

第一次双击会在浏览器里弹出一个**引导页**：

| 步骤 | 引导页会做什么 | 你要做的 |
|---|---|---|
| 1 | 检查本机有没有 Python | 没有的话，页面上有下载按钮和图文步骤 |
| 2 | 安装绘图组件 | 点「一键安装所需组件」，**只需一次**，装完永久离线可用 |
| 3 | 问你要不要桌面快捷方式 | 点「在桌面创建快捷方式」；不想建就点「暂不创建」 |
| 4 | 启动软件 | 浏览器自动打开界面 |

> **没有 Python 怎么办？**
> 引导页第 1 步会给出图文教程（大约 5 分钟）：下载官方安装包 → 双击安装 →
> **务必勾选 “Add python.exe to PATH”** → 装完关掉页面，重新双击 `启动.cmd`。
> 国内网络慢的话，页面上也给了国内镜像的下载按钮。
>
> 引导页本身也是双语的 —— 右上角有「中文 / English」按钮。

### 第 3 步：作图

1. 把数据文件**拖到左边的上传框**（也可以点击选择）。
2. 左边选图表类型 —— 程序已经帮你选好了合适的列，通常**什么都不用改**。
3. 右边切到「💾 导出与源码」，点按钮把 PNG / SVG / Python 源码拿走。

> 没有数据也能先试：左边有「**没有文件？先用示例数据试试**」按钮。

### macOS / Linux

```bash
./start.sh
```

---

## Docker 方式

```bash
docker compose up -d
# 浏览器打开 http://localhost:8501
docker compose down
```

端口只绑定 `127.0.0.1`，外部机器访问不到。镜像里预装了 `fonts-noto-cjk`，
中文标签能正常显示。

> **验证状态**：已在本机**真实构建并验收通过**（WSL 2 + Docker Desktop 4.103.0，
> WSL2 后端）：镜像体积 **917.9 MiB**（磁盘占用 240MB，≤1GB）、
> `docker compose up` 后 `/_stcore/health` 返回 200、
> 且在**镜像内部**真跑通了「读数据 → 清洗 → 出图」并解析出 `Noto Sans CJK SC` 字体。
> 另有一层不需要 Docker 的「容器同款验证」（`tests/container_test.py`，48 项全过）。
> 复现命令见[给开发者](#给开发者)。

---

## 导出与投稿

导出的图已经按投稿标准预设好了。提交前建议核对这几项：

| 项目 | 本工具的默认 | 怎么改 |
|---|---|---|
| 分辨率 | 300 DPI | 左边「导出分辨率」可切 600 DPI（超高清） |
| 字体 | Arial（无衬线）+ 微软雅黑（中文） | 左边「字体」可切成 Times New Roman（衬线） |
| 画布尺寸 | 期刊双栏 180mm | 左边「画布尺寸」可切单栏 85mm / 16:9 |
| 网格线 | 显示 | 「更多样式选项」里可关掉（部分期刊要求不要） |
| 坐标轴 | 只留左、下两条轴线 | 期刊通用规范 |
| SVG 文字 | 保留文字（可在矢量软件里改） | 可切成「转成路径」（任何设备显示都一致） |

**导出的 Python 源码**（`line_chart.py`）是**完整独立可运行**的：

```bash
python line_chart.py
```

它会把 PNG 和 SVG 存在**脚本自己旁边**并在窗口里显示图形。想改字体、改配色、加标注，
直接改这个文件里的参数即可。

数据**始终内嵌在脚本里**，所以这个文件是完全自包含的 —— 可以直接发给同。
小的数据直接以可读的 CSV 形式内嵌；大的数据用 gzip 压缩 + base64 编码，保证文件体积
不会失控。导出的 ZIP 里另外附了一份纯文本 `data.csv`，方便你拿数据去做别的分析。

这不是「另写一份实现」。程序**先生成这段源码，再执行这段源码**来画图，
所以**导出的图和导出的源码永远不会对不上**。

---

## 四条硬性设计

### 一、完全独立

一个自成一体的文件夹：自己的启动器、自己的依赖树、自己的引导页。
它**不装进你的 Python**，不碰你的 `site-packages`，不影响电脑上任何其它软件。
依赖都放在软件自己的 `vendor/site-packages/` 里。

### 二、全程不生成 `.exe`

- 整个程序是 Python + Streamlit，不使用任何打包工具。
- `pip install --target` 会生成一批 console-script 启动器
  （`streamlit.exe`、`f2py.exe`……），它们在安装完成后**立即被删除** ——
  本工具一律用 `python -m streamlit` 调用。
- 交付门禁会断言：**压缩包里一个 `.exe` 都没有**。

`.pyd` **保留** —— 它是 numpy / pandas / matplotlib 的原生扩展模块，
不是 `.exe`，也不会触发 Defender 对「打包件」的判定规则。

### 三、数据不出本机

程序只监听 `127.0.0.1`，没有遥测、没有更新检查、没有任何上传行为。
Docker 方式下端口绑定方式相同。

### 四、首次引导不假设用户懂技术

- 检测本机 Python 环境；没有的话，打开官方下载页（并给出国内镜像），
  配图文步骤。
- 绘图组件**只装一次**，走包内离线 wheel，不需要联网。
- 会问你要不要建桌面快捷方式 —— **只在引导页里问**。
  桌面快捷方式本身是静默启动的，以后**不会再问任何问题**。
- 全程不弹 PowerShell / 命令行窗口。Windows 下快捷方式指向 `pythonw.exe`，
  所有子进程都用 `CREATE_NO_WINDOW` 启动。
- 引导页本身是双语的。

整体体积也在 **1GB** 以内（交付压缩包约 **345MB**），
8GB 运存的普通办公本上跑得很流畅。

---

## 常见问题

**Q：双击 `启动.cmd` 一闪而过，什么都没发生？**
A：看日志。打开 `logs\launcher.log`，里面有每一步的记录。
最常见的原因是 Python 没装或版本太低 —— 按引导页的步骤装一次即可。

**Q：装组件很慢 / 卡住？**
A：包内自带离线安装包，正常情况下不需要联网。
离线安装**只**在「包里有你这个 Python 版本的精确依赖清单」时使用（3.11 / 3.12 / 3.13）。
程序**绝不会**拿别的版本的清单来顶 —— 那些 wheel 的 cp 标签根本对不上，
硬装只会更晚才失败、报错还更难懂。
其它 Python 版本（3.9 / 3.10 / 3.14 …）会自动改为联网安装（走清华镜像），
这时会慢一些，并且需要能上网。

**Q：图上的中文变成方框了？**
A：说明系统里没有中文字体。Windows 自带微软雅黑，一般不会遇到；
换到没装中文字体的系统时，Docker 方式已经预装了 Noto CJK。

**Q：能同时处理几个文件吗？**
A：当前版本一次处理一个文件，但导出的 ZIP 里会同时带上图、源码和数据 CSV。

**Q：数据会上传到网上吗？**
A：**不会。** 程序完全在你的电脑上运行，没有任何网络上传行为。
Docker 方式下，端口只绑定 `127.0.0.1`，外部机器访问不到。

**Q：会生成 .exe 吗？会不会被杀毒软件拦截？**
A：**不会生成任何本项目自己的 .exe**。程序是纯 Python，
没有用 PyInstaller 之类的打包工具，Defender 不会把它当可疑程序。
（依赖装在软件自己的 `vendor\site-packages` 目录里，不写你的 Python 环境，
也不影响电脑上其他软件。）

---

## 文件结构

```
启动.cmd            ← 双击这个
启动静默.vbs        ← 不想要命令行窗口时用这个
start.sh            ← macOS / Linux 用
launcher.py         ← 启动器（环境检测、装依赖、建快捷方式、启动）
app/
  main.py           ← 主界面
  dataio.py         ← 读取 / 清洗 / 列识别
  viz.py            ← 五种图表 + 源码生成
  theme.py          ← 期刊风格预设
  i18n.py           ← 中英文案总表
  userconf.py       ← 用户偏好与共享状态文件
guide/index.html    ← 首次启动的引导页（双语）
scripts/            ← 建快捷方式用的辅助脚本
vendor/
  wheels/           ← 离线安装包（不进 git，可用脚本重新下载）
  locks/            ← 按 Python 版本锁定的依赖清单（py3.11 / 3.12 / 3.13）
  site-packages/    ← 预置好的依赖（不进 git）
tests/              ← 七层测试（不随发布包分发）
docs/               ← 开发踩坑记录（改代码前建议先看）
logs/launcher.log   ← 运行日志
打包.py              ← 打包脚本（中文文件名，Windows 上顺手）
```

> **为什么 `vendor/` 下有两份依赖？**
> `site-packages/` 是**已经装好的**依赖，Python 3.13 的机器上**解压即用**，
> 不用装任何东西；`wheels/` 是**安装包**，给 Python 3.11 / 3.12 的机器用，
> 首次启动时自动从本地装一次（不联网，约 100 秒）。
> 两者都在包里，所以换任何一台机器都能离线用起来。

---

## 给开发者

### 跑测试

测试**必须跑在交付依赖上**（`vendor\site-packages`），不能跑在开发机环境里 ——
否则「开发机 3.10 能用、交付包 3.11 炸」这类问题会活到用户手上。

```powershell
$env:PYTHONPATH = "vendor\site-packages"
$env:MPLBACKEND = "Agg"
$env:PYTHONIOENCODING = "utf-8"

python tests\smoke_test.py     # 读数据 → 清洗 → 出图 → 导出 → 源码能独立运行
python tests\ui_test.py        # Streamlit AppTest：界面、5 种图、导出源码
python tests\i18n_test.py      # 双语层完整、占位符一致、英文不留中文
python tests\e2e_test.py       # 真进程：启动器、快捷方式、引导页 API、状态标记
python tests\regression_test.py  # 每个已知缺陷一条断言，防止改回去
python tests\cmd_launcher_test.py  # 真跑 启动.cmd（有/无 py 启动器两种情况）
python tests\gate_selftest.py  # 反向自测：确认交付门禁该红的时候真的会红
python tests\multipython_test.py --python "<3.11 的解释器>" --expect-lock  # 换个 Python 版本真跑一遍
python tests\container_test.py --python "<3.11 的解释器>"  # 镜像同款验证（不需要 Docker）
```

`e2e_test.py` 会真的拉起 Streamlit、真的创建桌面快捷方式，
Windows 上需要登录的桌面会话。
`gate_selftest.py` 要重打一遍 345MB 的包，比较慢，跑之前先确认 `dist\` 里有交付包。

### 多 Python 版本验证

交付包对外承诺支持 **Python 3.11 / 3.12 / 3.13**，
所以这三个版本都要**真的跑一遍**——开发机只有一个解释器是不够的：

```bash
conda create -y -n expviz311 python=3.11 --override-channels -c <镜像>
conda create -y -n expviz312 python=3.12 --override-channels -c <镜像>
python tests\multipython_test.py --python E:\Anaconda3\envs\expviz311\python.exe --expect-lock
python tests\multipython_test.py --python E:\Anaconda3\envs\expviz312\python.exe --expect-lock
```

它会在**目标解释器**里做纯离线安装（用包内的 wheel 和对应版本的锁），
再用装出来的那份依赖读数据 → 清洗 → 出图。

> 这条验证真抓出过一个大坑：`app/theme.py` 里的 f-string 表达式带了反斜杠，
> 那在 Python 3.12 之前是**语法错误** —— 开发机（3.13）完全正常，
> 但 3.11 用户一启动就崩，Docker 镜像（`python:3.11-slim`）也一样。
> 详见 `docs/开发踩坑记录.md` 的 B4。

### 打包

```powershell
python 打包.py --all        # 离线 wheel 仓库 + 预置依赖 + 交付 zip + 交付门禁
python 打包.py --zip        # 只打 zip
```

`打包.py` 会先从清华镜像拉 wheel（官方源在部分网络下不可用），
把锁定的依赖装进 `vendor\site-packages`，
按 Python 版本锁死精确版本，把入口脚本规范成纯 ASCII + CRLF，
然后跑**交付门禁** —— 门禁断言的是 **zip 里的产物**，不是代码：

- 入口文件在第一层（不能套两层目录）
- `numpy/pandas/matplotlib` 下**必须有 .pyd**
- `.cmd` / `.vbs` 必须是纯 ASCII + CRLF
- `.pyc` 只允许来自预置依赖（**必须带**，否则用户首次启动要现编译依赖，很慢），
  仓库自己的字节码缓存仍然要排除；`.exe` 一个都不能有
- 体积 < 1GB

> 门禁之所以要断言**产物**：排除规则写错了在开发机上看不出来 ——
> 因为开发机的依赖本来就是装好的。

### 验证 Docker 镜像

**先跑不需要 Docker 的那一层**：

```powershell
python tests\container_test.py --python "E:\Anaconda3\envs\expviz311\python.exe"
```

它做三件事：依赖在 manylinux/cp311 上做**解析预演**、
用**和 Dockerfile 完全相同的命令**（参数逐项比对）真起一次服务并打 `/_stcore/health`、
静态校验 Dockerfile（COPY 的源、CMD 的参数、EXPOSE 与 HEALTHCHECK 的端口）。

**真正的构建**（需要 WSL 2 + Docker Desktop；装的时候要管理员权限并重启一次）：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tools\install-docker-env.ps1   # 装完重启一次
powershell -ExecutionPolicy Bypass -File scripts\tools\docker-build-verify.ps1   # 构建 + 验收
```

或手动：

```bash
docker build -t expviz:1.0 .
docker images expviz:1.0          # 体积应 ≤ 1GB
docker compose up -d
curl -f http://127.0.0.1:8501/_stcore/health   # 应返回 200
docker compose down
```

> 国内拉 Docker Hub 会超时（`registry-1.docker.io` 连不上）。
> 两个办法：在 `%USERPROFILE%\.docker\daemon.json` 里配
> `"registry-mirrors": ["https://docker.m.daocloud.io"]`（全局生效），
> 或者构建时 `--build-arg BASE_IMAGE=docker.m.daocloud.io/library/python:3.11-slim`。
> 容器里 `pip install` 同理，Dockerfile 默认走清华镜像。

也可以推上 GitHub，让 CI 每次推送都替你构建并验收
（`.github/workflows/docker-build.yml`：构建 → 查体积 → 起容器 → 健康检查）。

### 加一种新图表

在 `app/viz.py` 里写一个 `_code_xxx()` 返回源码字符串，注册进 `_GENERATORS` 即可。
导出的 PNG / SVG / 源码会自动跟上 —— 因为这三样都来自同一段生成的源码。

### 加一种语言

1. 在 `app/i18n.py` 里把文案改成 `(zh, en, xx)` 元组。
2. 在 `LANG_NAMES` 和 `LANG_ORDER` 里加上这个语言。
3. 选项类映射（`CHART_LABELS`、`PALETTE_LABELS`……）同样加一项。
4. `tests/i18n_test.py` 会告诉你漏了什么 —— 它会检查各语言的 key 集合和
   占位符集合是否一致。

### 改代码之前

先看 [`docs/开发踩坑记录.md`](docs/开发踩坑记录.md)（英文版
[`docs/DEVELOPMENT-NOTES.md`](docs/DEVELOPMENT-NOTES.md)）。
里面记的是**这个工具开发时真实踩到的坑**（依赖锁、wheel 标签、
`.pyd` 被误排除、matplotlib 3.11 的 API 变化、cmd.exe 读批处理的编码规则……），
每条都写成「现象 → 真因 → 解法 → 怎么自证」。

几条最容易再踩的：

- **测试必须跑在交付依赖上**（`vendor/site-packages`），不能跑在开发机环境里 ——
  否则「开发机 3.10 能用、交付包 3.11 炸」这类问题会活到用户手上。
- **`.cmd` / `.vbs` 必须是纯 ASCII + CRLF** —— cmd.exe 按 ANSI 代码页读批处理，
  文件里有中文会把行边界解析错乱（`nor was unexpected at this time`）。
- **打包后必须解压到空目录再真跑一遍** —— 排除规则写错了，在开发机上看不出来。

---

## 许可证

[MIT](LICENSE) —— 完整条款见 LICENSE 文件。

> 版权所有 © 2026 颜九禾。任何人都可以使用、修改、再分发本工具，
> 包括用于商业目的；唯一的要求是：版权声明与这段许可证文本要随文件一起保留。
