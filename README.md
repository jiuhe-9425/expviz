# Experimental Data Visualization Tool

**[中文文档](README.zh-CN.md) · [中文说明 (打包内)](README.zh-CN.md)**

A self-contained, **local-only** plotting tool for wet-lab data. Drop in a CSV or
Excel file, get publication-ready figures — no code, no server, no upload.

- **Runs entirely on your machine.** Nothing is uploaded anywhere.
- **No `.exe` is ever produced.** Pure Python, no PyInstaller-style bundling, so
  Windows Defender has nothing to complain about.
- **Fully bilingual** — 中文 / English, switchable at runtime.
- **Offline dependencies are bundled**, so it works on a lab machine with no
  internet connection.

**Author** · 颜九禾 · [MIT licensed](LICENSE)

---

## Table of contents

- [What it does](#what-it-does)
- [Getting the tool](#getting-the-tool)
- [Quick start (Windows)](#quick-start-windows)
- [Quick start (Docker)](#quick-start-docker)
- [Exporting figures for a paper](#exporting-figures-for-a-paper)
- [The four design requirements](#the-four-design-requirements)
- [Frequently asked questions](#frequently-asked-questions)
- [Repository layout](#repository-layout)
- [For developers](#for-developers)
- [License](#license)

---

## What it does

Drop your raw experimental data (CSV or Excel) into the upload box and the tool will:

1. **Clean the data** — tidy up column names, detect numeric columns, handle missing
   values, drop duplicate rows. Every change is *reported*, never applied silently.
2. **Work out what each column is** — numeric, grouping, or time axis. You do not have
   to specify anything.
3. **Draw publication-ready figures** — line / bar / scatter / heatmap / box plot,
   with fonts, sizes, palette and axis formatting preset to journal requirements.
4. **Export in one click** — high-resolution PNG, vector SVG, the cleaned CSV, and the
   **matching Python source code** so you can tweak it afterwards.

Five chart types are included: **line**, **bar**, **scatter**, **heatmap**
(correlation matrix or grouped mean) and **box plot**.

### Bilingual, and the language never leaks into your files

The interface (and the first-run guide) is Chinese and English. The language is a
**runtime switch** — one build serves both audiences.

What stays constant regardless of language:

- **Option ids** (`nature`, `science`, `final`, `sans`, …) — switching language does
  not change what is stored in your config.
- **Export filenames** — always ASCII (`line_chart.png`, `data.csv`, …), so they are
  safe on every filesystem and readable by international collaborators.

Switching to English also switches the language of the **generated Python source**:
the exported `.py` contains English comments and no stray Chinese.

---

## Getting the tool

### Option 1 — download the release archive (recommended)

Go to the **Releases** page of this repository and download
`expviz-v1.0.2.zip` (about 345 MB). Unzip it anywhere and double-click
`启动.cmd`.

The archive already contains the Python dependencies, so there is nothing to install
on a machine that already has Python 3.13 — it works straight after unzipping.

#### If the download stalls (China network)

GitHub serves release assets from `release-assets.githubusercontent.com`, and on some
Chinese networks that domain is **DNS-poisoned** (resolved to `127.0.0.1` or `0.0.0.0`).
You get "the download button does nothing", "0 bytes", or a connection timeout —
**the file itself is fine**, the link is being pointed at a black hole.

Three ways out, best first:

1. **Change network, or use a proxy** — the most reliable and the least private-data
   involved. Try another of campus / mobile / hotspot; or put a proxy in the browser
   and click download again.
2. **Put an accelerator prefix in front of the link** — the original URL stays
   byte-for-byte the same, you only prepend a domain:

   ```
   original:    https://github.com/jiuhe-9425/expviz/releases/download/v1.0.2/expviz-v1.0.2.zip
   accelerated: https://gh-proxy.com/https://github.com/jiuhe-9425/expviz/releases/download/v1.0.2/expviz-v1.0.2.zip
   ```

   On 2026-12-24 these were verified to serve this exact attachment
   (HTTP 200, `content-length` matching the asset): `https://gh-proxy.com/`,
   `https://ghproxy.net/`, `https://xsadwsd.kdns.fr/`, `https://fastgit.cc/`

   > ⚠️ These are **third-party public services** — the traffic passes through someone
   > else's server, and they go down or change domain from time to time. If that
   > bothers you, use option 1.

3. **Use a multi-threaded downloader** — feed the accelerated link to IDM / Motrix /
   Thunder. A single cross-border connection cannot saturate the link.

**Check the file once it is down** — an accelerator is a relay and can read, or even
alter, what it passes on. The **SHA256** of this archive is in the release notes:

```
Windows (PowerShell): Get-FileHash .\expviz-v1.0.2.zip -Algorithm SHA256
macOS / Linux:        shasum -a 256 expviz-v1.0.2.zip
```

> If you simply cannot get this 345 MB file, "Option 2 — run it from the source tree"
> and the Docker route both work without it: they only need the (small) repository
> source, not the 345 MB bundle of offline dependencies.

### Option 2 — run it from the source tree

```bash
git clone <this repository>
cd <repo>
pip install -r requirements.txt
python -m streamlit run app/main.py
```

This route needs Python 3.9 or newer and an internet connection for the install.
The release archive is the better option for lab machines that are offline.

---

## Quick start (Windows)

### 1. Unpack

Unzip the release archive into **any folder** (the desktop is fine).

> The first level of the archive should contain `启动.cmd`. If you find an extra
> nested folder, drag the *contents* of the inner folder out one level.

### 2. Double-click `启动.cmd`

The first launch opens a **guide page in your browser**:

| Step | What the guide does | What you do |
|---|---|---|
| 1 | Checks whether Python is present | If not, follow the illustrated steps on the page |
| 2 | Installs the plotting components | Click *Install the components* — **once only** |
| 3 | Asks whether to create a desktop shortcut | Click *Create the desktop shortcut*, or *Skip for now* |
| 4 | Starts the tool | Your browser opens automatically |

> **No Python?** Step 1 of the guide gives a short illustrated tutorial (about five
> minutes): download the official installer → run it → **tick "Add python.exe to
> PATH"** → close the page and double-click `启动.cmd` again. A China mirror download
> button is provided for slow networks.
>
> The guide page itself is bilingual — use the 中文 / English buttons in the top
> right corner.

### 3. Make a figure

1. **Drag your data file** into the upload box on the left (or click to browse).
2. Pick a chart type on the left — the tool has usually already chosen sensible
   columns, so there is often nothing to change.
3. Switch to the **💾 Export** tab on the right and take the PNG / SVG / Python
   source.

> No data to hand? Press **"Try it with the sample data"** in the sidebar first.

### macOS / Linux

```bash
./start.sh
```

---

## Quick start (Docker)

```bash
docker compose up -d
# open http://localhost:8501
docker compose down
```

The port is bound to `127.0.0.1` only, so the container is not reachable from other
machines. `fonts-noto-cjk` is installed in the image so Chinese labels render
correctly.

> **Verification status**: the image has been **really built and verified** on this
> machine (WSL 2 + Docker Desktop 4.103.0, WSL2 backend): image size **917.9 MiB**
> (240 MB on disk, ≤ 1 GB), `docker compose up` answers `/_stcore/health` with 200,
> and inside the image the app really runs data → clean → draw with the CJK font
> resolving to `Noto Sans CJK SC`. On top of that there is a Docker-free
> "image-identical" check (`tests/container_test.py`, 48 assertions, all passing).
> See [For developers](#for-developers) for the exact commands.

---

## Exporting figures for a paper

The defaults are already aimed at journal submission. Check these before you submit:

| Item | Default here | How to change it |
|---|---|---|
| Resolution | 300 DPI | *Export resolution* → 600 DPI |
| Fonts | Arial (Latin) + a CJK font for Chinese | *Font* → Times New Roman (serif) |
| Canvas size | Journal double column, 180 mm | *Canvas size* → single column 85 mm / 16:9 |
| Grid lines | shown | *More style options* → turn off (some journals forbid them) |
| Axes | left and bottom only | journal convention |
| SVG text | kept as editable text | switch to *convert to paths* for identical rendering everywhere |

### The exported Python script is real, runnable code

`line_chart.py` is a **complete standalone script**:

```bash
python line_chart.py
```

It writes the PNG and the SVG next to itself and shows the figure. Edit the
parameters at the top to change the font, the palette or add an annotation.

The data is always **embedded in the script**, so the file is completely
self-contained — you can send it to a colleague as-is. Small datasets are embedded
as readable CSV; large ones are gzip-compressed and base64-encoded to keep the file
size sane. The export ZIP additionally contains the plain `data.csv` if you want the
numbers in a spreadsheet.

This is not a re-implementation. The tool *generates* the script and then *executes
that very script* to produce the figure, so **the exported image and the exported
code can never drift apart**.

---

## The four design requirements

These were the constraints the tool was built against.

### 1. Completely standalone

A self-contained folder: its own launcher, its own dependency tree, its own guide
page. It does not install into your Python, does not touch your `site-packages`, and
does not affect any other software on the machine. Dependencies live in
`vendor/site-packages/` inside the tool folder.

### 2. Zero `.exe`, pure Python + Streamlit

- The whole application is Python + Streamlit. No bundler, no `PyInstaller`.
- `pip install --target` generates console-script launchers (`streamlit.exe`,
  `f2py.exe`, …). They are **deleted right after the install** — the tool only ever
  calls `python -m streamlit`.
- The release gate asserts that the shipped archive contains **no `.exe` at all**.

`.pyd` files *are* kept — they are the native extension modules of
numpy/pandas/matplotlib, they are not `.exe`, and they do not trigger Defender's
heuristics for packed executables.

### 3. Everything happens on the machine

The app binds to `127.0.0.1`. There is no telemetry, no update check, no upload.
The Docker image binds the same way.

### 4. A first-run guide that does not assume any technical skill

- Detects the local Python environment; if there is none, it opens the official
  download page (plus a China mirror) with illustrated steps.
- Installs the plotting components **once**, offline, from the bundled wheels.
- Asks whether to create a desktop shortcut — **only when the guide is running**.
  The desktop shortcut itself launches silently and never asks anything again.
- No PowerShell or console window is shown to the user. On Windows the shortcut
  points at `pythonw.exe`; every child process is spawned with `CREATE_NO_WINDOW`.
- The guide page itself is bilingual.

The whole thing also stays under the **1 GB** budget (the release archive is about
**345 MB**) and runs smoothly on an ordinary 8 GB office laptop.

---

## Frequently asked questions

**Q: `启动.cmd` flashes once and nothing happens.**
Look at `logs/launcher.log` — every step is recorded there. The most common cause is
that Python is missing or too old; the guide page tells you how to fix it.

**Q: Installing the components is slow or hangs.**
The archive ships offline wheels, so no internet access should be needed. The offline
path is used **only** when your Python version has an exact dependency lock inside
the archive (3.11, 3.12 or 3.13). The launcher never reuses another version's lock —
those wheels simply do not fit, so trying would only fail later and more confusingly.
On any other Python (3.9 / 3.10 / 3.14 …) it falls back to an online install through
the Tsinghua mirror, which is slower and needs a network connection.

**Q: Chinese characters in my figure came out as empty boxes.**
The machine has no CJK font installed. Windows ships Microsoft YaHei, so this is
rare; the Docker image already includes Noto CJK.

**Q: Can it handle several files at once?**
Not in this version — one file at a time. The exported ZIP does bundle the figure,
the source and the data CSV together.

**Q: Is my data uploaded anywhere?**
**No.** The program runs entirely on your computer and performs no network uploads.
Under Docker the port is bound to `127.0.0.1` and is not reachable from outside.

**Q: Will it generate `.exe` files, and will antivirus block it?**
The tool never generates an `.exe` of its own. It is pure Python and uses no bundler,
so Defender has nothing to flag. Its dependencies live in the tool's own
`vendor/site-packages/` directory and never touch your Python installation.

---

## Repository layout

```
启动.cmd              ← double-click this (Windows)
启动静默.vbs          ← same, without a console window
start.sh              ← macOS / Linux
launcher.py           ← launcher: detect → install → shortcut → start
app/
  main.py             ← the Streamlit interface
  dataio.py           ← reading, cleaning, column-role detection
  viz.py              ← the five chart types + source generation
  theme.py            ← journal style presets
  i18n.py             ← the bilingual string table
  userconf.py         ← preferences and the shared state file
guide/index.html      ← the first-run guide (bilingual)
scripts/              ← helper script for creating the shortcut
vendor/
  wheels/             ← offline wheel repository (not in git; rebuildable)
  locks/              ← exact dependency pins per Python version (3.11/3.12/3.13)
  site-packages/      ← the pre-installed dependencies (not in git)
tests/                ← seven test layers (not shipped in the release archive)
docs/                 ← development notes — read before changing the code
logs/launcher.log     ← runtime log
打包.py                ← packaging script (Chinese name, Windows-friendly)
```

> **Why are there two dependency trees under `vendor/`?**
> `site-packages/` holds **already installed** dependencies: on a Python 3.13 machine
> the tool works straight after unzipping, with nothing to install. `wheels/` holds
> the **installers**, used on Python 3.11 / 3.12 machines, where the launcher installs
> once from local files (offline, about 100 seconds). Both ship in the archive, so the
> tool works offline on any of them.

---

## For developers

### Running the tests

The tests **must run against the delivered dependencies**, not against whatever
Python happens to be on your machine — otherwise "works on 3.10, explodes on the
delivered 3.11" bugs survive all the way to the user.

```powershell
$env:PYTHONPATH = "vendor\site-packages"
$env:MPLBACKEND = "Agg"
$env:PYTHONIOENCODING = "utf-8"

python tests\smoke_test.py     # data → clean → draw → export → generated script runs
python tests\ui_test.py        # Streamlit AppTest: the UI, all five chart types
python tests\i18n_test.py      # the bilingual layer is complete and consistent
python tests\e2e_test.py       # real processes: launcher, shortcut, guide API, state
python tests\regression_test.py  # one assertion per known defect, so it stays fixed
python tests\cmd_launcher_test.py  # really executes 启动.cmd, with and without py.exe
python tests\gate_selftest.py  # proves the release gate actually fails when it should
python tests\multipython_test.py --python "<a 3.11 interpreter>" --expect-lock
python tests\container_test.py --python "<a 3.11 interpreter>"  # image-identical check (no Docker needed)
```

`e2e_test.py` starts a real Streamlit server and creates a real desktop shortcut, so
on Windows it needs a desktop session.

### Verifying another Python version

The release archive claims support for **Python 3.11 / 3.12 / 3.13**, so all three
have to actually run — one interpreter on the dev machine is not enough:

```bash
conda create -y -n expviz311 python=3.11 --override-channels -c <mirror>
conda create -y -n expviz312 python=3.12 --override-channels -c <mirror>
python tests\multipython_test.py --python <env>/python.exe --expect-lock
```

It performs a **fully offline** install inside the target interpreter (using the
wheels and the matching lock file shipped in the archive), then reads data → cleans
it → draws a chart with the freshly installed dependencies.

> This check caught a real one: `app/theme.py` had a backslash inside an f-string
> expression, which is a **syntax error** before Python 3.12. The dev machine
> (3.13) was perfectly happy; users on 3.11 crashed on startup, and so did the
> Docker image (`python:3.11-slim`). See entry B4 in `docs/DEVELOPMENT-NOTES.md`.

### Building the release

```powershell
python 打包.py --all        # offline wheel repository + pre-installed deps + release zip + release gate
python 打包.py --zip        # only the zip
```

`打包.py` downloads the wheels from the Tsinghua mirror first (the official index is
unusable on some networks), installs the pinned dependencies into
`vendor/site-packages/`, pins exact versions per Python version, normalises the entry
scripts to pure ASCII + CRLF and then runs the **release gate**, which asserts
against the *contents of the zip*:

- the entry script is in the top level
- `numpy/pandas/matplotlib` contain `.pyd` files
- the `.cmd` / `.vbs` files are pure ASCII with CRLF
- `.pyc` files are only allowed inside the bundled dependencies (they **must** be
  there, otherwise the user's first launch has to compile them — which is slow);
  the repository's own bytecode caches are still excluded. There are no `.exe` files
- the archive stays under 1 GB

> The gate has to assert the **artefact**, not the code: an exclusion-rule mistake is
> invisible on the dev machine, because its dependencies are already installed.

### Verifying the Docker image

**First run the layer that needs no Docker at all**:

```powershell
python tests\container_test.py --python "E:\Anaconda3\envs\expviz311\python.exe"
```

It does three things: a **resolution dry run** of the dependency set against
manylinux/cp311, a real start of the service using **exactly the command in the Dockerfile**
(parameters compared flag by flag) with a `/_stcore/health` request, and a static check of the
Dockerfile itself (COPY sources, CMD parameters, EXPOSE vs. the HEALTHCHECK port).

**The real build** (needs WSL 2 + Docker Desktop; installing them needs administrator
rights and one reboot):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tools\install-docker-env.ps1   # then reboot
powershell -ExecutionPolicy Bypass -File scripts\tools\docker-build-verify.ps1   # build + verify
```

Or by hand:

```bash
docker build -t expviz:1.0 .
docker images expviz:1.0          # size must stay under 1 GB
docker compose up -d
curl -f http://127.0.0.1:8501/_stcore/health   # must return 200
docker compose down
```

> Docker Hub is hard to reach from China (`registry-1.docker.io` times out). Either
> configure `"registry-mirrors": ["https://docker.m.daocloud.io"]` in
> `%USERPROFILE%\.docker\daemon.json` (applies globally), or build with
> `--build-arg BASE_IMAGE=docker.m.daocloud.io/library/python:3.11-slim`.
> `pip install` inside the container has the same problem, which is why the
> Dockerfile defaults to the Tsinghua mirror.

You can also push to GitHub and let CI build and verify the image on every push
(`.github/workflows/docker-build.yml`: build → size check → start the container → health check).

### Adding a chart type

Write a `_code_xxx()` in `app/viz.py` that returns the source code as a string and
register it in `_GENERATORS`. The PNG, the SVG and the exported `.py` follow
automatically, because all three come from the same generated script.

### Adding a language

1. Add the new strings to `app/i18n.py` as `(zh, en, xx)` tuples.
2. Add the language to `LANG_NAMES` and `LANG_ORDER`.
3. Extend the label maps (`CHART_LABELS`, `PALETTE_LABELS`, …) the same way.
4. `tests/i18n_test.py` will tell you what you missed — it checks that every language
   has the same keys and the same placeholders.

### Before you change anything

Read [`docs/DEVELOPMENT-NOTES.md`](docs/DEVELOPMENT-NOTES.md) first. It records the
**real** problems hit while building this tool (dependency pinning, wheel tags, `.pyd`
files being accidentally excluded, the matplotlib 3.11 API change, how cmd.exe reads
batch files, …), each written as *symptom → root cause → fix → how to prove it*.

The three that get re-discovered most often:

- **Tests must run against the delivered dependencies**, not the dev machine.
- **`.cmd` / `.vbs` must be pure ASCII with CRLF** — cmd.exe reads batch files using
  the console ANSI code page, and Chinese characters shift the line boundaries
  (`nor was unexpected at this time`).
- **Always unpack the package into an empty directory and run it again** — a broken
  exclusion rule cannot show up on the dev machine.

---

## License

[MIT](LICENSE) — see the LICENSE file for the full text.

> Copyright © 2026 颜九禾. Anyone may use, modify and redistribute this tool,
> including commercially; the only requirement is that the copyright notice and
> the licence text travel with the copies.
