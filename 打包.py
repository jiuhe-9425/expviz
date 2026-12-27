#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
打包脚本：离线依赖仓库 + 交付 zip。

三件事：
1. **离线 wheel 仓库** —— 把第三方依赖下载成 .whl 放进 vendor/wheels/，
   目标机器装依赖时不需要联网（`pip install --no-index --find-links`）。
2. **扁平 zip** —— 解压出来第一层就是「启动.cmd」，不会出现「套两层目录」。
3. **跳过名单只有一个事实源** —— 跳过规则全部来自 .gitignore / .packageignore，
   代码里**不写死任何文件名单**。

用法：
    python 打包.py --wheelhouse          # 只构建离线依赖仓库
    python 打包.py --zip                 # 只打 zip
    python 打包.py --all                 # 两样都做（默认）
    python 打包.py --all --platforms win_amd64 manylinux_x86_64
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"
WHEELS = VENDOR / "wheels"
DIST = HERE / "dist"
REQUIREMENTS = HERE / "requirements.txt"
PKG_NAME = "实验数据可视化工具"
# 交付包版本号：**唯一来源就在这一行**，别在别处再写一遍版本号。
PKG_VERSION = "v1.0.2"

# 目标 Python 版本 → wheel 的 ABI 标签
PY_TARGETS = [("3.11", "cp311"), ("3.12", "cp312"), ("3.13", "cp313")]
# 目标平台（pip 的 --platform 取值）
PLATFORMS = {
    "win_amd64": ("win_amd64", "cp"),
    "manylinux_x86_64": ("manylinux2014_x86_64", "cp"),
}

# 下载索引。默认走清华镜像 —— 实测官方 pypi.org 在部分网络下会长时间无响应
# （5 分钟 0 个文件），换清华镜像后 12.6MB / 5.3s。镜像不可用时自动回退官方源。
INDEX_MIRRORS = [
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://pypi.org/simple",
]


# ====================================================================== 忽略规则
def parse_ignore_file(path: Path) -> list:
    """解析 .gitignore / .packageignore。目录规则 / 文件名通配 / 相对路径分开处理。"""
    rules = []
    if not path.is_file():
        return rules
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        negate = line.startswith("!")
        if negate:
            line = line[1:].strip()
        dir_only = line.endswith("/")
        line = line.rstrip("/")
        anchored = line.startswith("/")
        if anchored:
            line = line.lstrip("/")
        if not line:
            continue
        rules.append({"pat": line, "dir_only": dir_only,
                      "anchored": anchored, "negate": negate})
    return rules


def _match_anchored(rel: str, pat: str) -> bool:
    """
    根锚定匹配：**只**从根目录那一层开始比。

    为什么不能简单地用 fnmatch(rel, pat)：
    fnmatch 里的 `*` 会连 `/` 一起吃掉，于是
      rel="vendor/site-packages/pandas/core/tools"、pat="tools"
    里的 `fnmatch(rel, "*.png")` 这类写法会**跨层级乱命中**。
    真实踩过的坑：规则写成 `tools/`（非锚定），
    结果把 vendor/site-packages/pandas/core/tools/ 整个吞掉，
    交付包里 `import pandas` 直接 ModuleNotFoundError。
    而开发机上文件本来就在，这个 bug 完全看不出来。

    所以锚定规则按路径分量逐级比：
      "/tools/"  → 只匹配根目录的 tools/ 及其内容
      "/*.png"   → 只匹配根目录下的 png 文件，不动嵌套目录里的
    """
    parts = rel.split("/")
    pparts = pat.split("/")
    if len(pparts) > len(parts):
        return False
    for i, pp in enumerate(pparts):
        if not fnmatch.fnmatchcase(parts[i], pp):
            return False
    return True


def _match(rel: str, rule: dict) -> bool:
    pat = rule["pat"]
    name = rel.rsplit("/", 1)[-1]
    if rule["anchored"]:
        # 根锚定：只从根那一层开始比，不会命中更深层的同名目录
        return _match_anchored(rel, pat)
    if fnmatch.fnmatch(rel, pat):
        return True
    if fnmatch.fnmatch(name, pat):
        return True
    if any(fnmatch.fnmatch(part, pat) for part in rel.split("/")[:-1]):
        return True
    if fnmatch.fnmatch(rel, pat + "/*"):
        return True
    return False


def is_ignored(rel: str, rules: list) -> bool:
    ignored = False
    for rule in rules:
        hit = _match(rel, rule)
        if rule["negate"]:
            if hit:
                ignored = False
        elif hit:
            ignored = True
    return ignored


def collect_rules() -> list:
    """
    交付包的跳过规则 —— **唯一事实源是 .packageignore**。

    为什么不用 .gitignore：
    两者的「排除」含义不同。vendor/site-packages/ 是预置的离线依赖（约 300MB），
    **要进交付包**（解压即用），但**不能进 git**。
    如果打包也读 .gitignore，这两件事没法同时成立。

    .gitignore 管 git，.packageignore 管交付包，各自单一事实源。
    """
    return parse_ignore_file(HERE / ".packageignore")


# ====================================================================== 离线依赖
def build_wheelhouse(platforms: list, python_targets: list) -> int:
    WHEELS.mkdir(parents=True, exist_ok=True)

    total_new = 0
    for plat_key in platforms:
        plat, impl = PLATFORMS[plat_key]
        for pyver, abi in python_targets:
            tag = f"{plat_key}-py{pyver}"
            print(f"\n[wheelhouse] {tag}", flush=True)
            ok = False
            for index in INDEX_MIRRORS:
                cmd = [
                    sys.executable, "-m", "pip", "download",
                    "--only-binary=:all:",
                    "--platform", plat,
                    "--implementation", impl,
                    "--python-version", pyver,
                    "--abi", abi,
                    "--timeout", "30",
                    "--retries", "2",
                    "-i", index,
                    "--dest", str(WHEELS),
                    "-r", str(REQUIREMENTS),
                ]
                print(f"  索引：{index}", flush=True)
                r = subprocess.run(cmd, capture_output=True, text=True)
                if r.returncode == 0:
                    print(f"  [OK] {tag} 完成（{index}）", flush=True)
                    ok = True
                    break
                print(f"  [WARN] {tag} 失败：\n{r.stderr[-600:]}", flush=True)
            if not ok:
                print(f"  [FAIL] {tag} 所有索引都失败", flush=True)

    # 去重：同名文件只留一份（pip 多次下载同一版本会覆盖，内容一致）
    seen = {}
    for whl in WHEELS.glob("*.whl"):
        key = whl.name
        if key in seen:
            whl.unlink()
        else:
            seen[key] = whl

    size = sum(f.stat().st_size for f in WHEELS.glob("*.whl"))
    print(f"\n[wheelhouse] 共 {len(seen)} 个 wheel，合计 {size / 1024 / 1024:.1f} MB")
    return len(seen)


# ====================================================================== 预置依赖
def build_deps(target: Path | None = None) -> bool:
    """
    把「已经装好」的依赖装进 vendor/site-packages/ —— 这份树会**进交付包**，
    让目标机（Python 版本匹配时）解压即用，不用装任何东西。

    为什么目录名必须含 "site-packages"：
    Streamlit 判断自己是不是「开发模式」靠的就是安装路径里有没有
    site-packages / dist-packages 字样（streamlit/config.py 的
    _global_development_mode）。认成开发模式的话，它会拒绝 --server.port
    （直接 RuntimeError 起不来），还会把 CORS 放宽成 *。

    装完必须删掉 pip 生成的 console-script 启动器（.exe）——
    需求明确要求「全程不生成任何 .exe 格式文件」。
    """
    import sys as _sys
    dest = Path(target) if target else VENDOR / "site-packages"
    pyver = f"{_sys.version_info.major}.{_sys.version_info.minor}"
    lock = VENDOR / "locks" / f"requirements-py{pyver}.txt"
    if not lock.is_file():
        print(f"[deps] 找不到锁文件 {lock.name}，请先构建 wheelhouse")
        return False
    if not WHEELS.is_dir() or not any(WHEELS.glob("*.whl")):
        print("[deps] vendor/wheels 是空的，请先构建 wheelhouse")
        return False

    dest.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "--ignore-installed",
           "--no-index", "--find-links", str(WHEELS), "--target", str(dest),
           "--disable-pip-version-check", "-r", str(lock)]
    print(f"[deps] 装到 {dest}（Python {pyver}，锁文件 {lock.name}）")
    proc = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print(f"[deps] 安装失败：\n{(proc.stdout or '')[-800:]}\n{(proc.stderr or '')[-800:]}")
        return False

    # 删掉 console-script 启动器：全是 .exe，一个都不能留
    n = 0
    for exe in dest.rglob("*.exe"):
        try:
            exe.unlink()
            n += 1
        except Exception:
            pass
    # bin/ 目录里的 shebang 脚本带着**打包机的 Python 绝对路径**，整个删掉
    shutil.rmtree(dest / "bin", ignore_errors=True)
    print(f"[deps] 完成，清理了 {n} 个 .exe 启动器")
    return True


# ====================================================================== 锁文件
import re

_WHEEL_RE = re.compile(
    r"^(?P<name>.+?)-(?P<ver>\d[^-]*?)(-(?P<build>\d[^-\s]*?))?"
    r"-(?P<py>[^-]+)-(?P<abi>[^-]+)-(?P<plat>[^-]+)\.whl$")


def _cp_tag(pyver: str) -> str:
    """'3.11' -> 'cp311'；'3.9' -> 'cp39'。CPython 的 ABI 标签是主次版本拼接，不是点分。"""
    parts = pyver.split(".")
    major = parts[0]
    minor = parts[1] if len(parts) > 1 else "0"
    return "cp" + major + minor.zfill(2)


def _cp_tuple(pyver: str) -> tuple:
    parts = pyver.split(".")
    return (int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)


def _wheel_matches(wheel_name: str, pyver: str) -> bool:
    """判断某个 wheel 能不能装到目标 Python 版本上。"""
    m = _WHEEL_RE.match(wheel_name)
    if not m:
        return False
    py_tag, abi_tag = m.group("py"), m.group("abi")
    if py_tag in ("py3", "py2.py3", "py2", "py"):
        return True
    if py_tag == _cp_tag(pyver):
        return True
    # abi3：基线版本在 **py 标签** 里（文件名形如 cp310-abi3），
    # 不是在 abi 标签里 —— abi 标签只有 "abi3" 三个字。
    # 例：protobuf-7.37.1-cp310-abi3-win_amd64.whl 能装到 3.10 及以上。
    if "abi3" in abi_tag:
        m2 = re.match(r"cp(\d+)", py_tag)
        if m2:
            base = m2.group(1)
            base_tuple = (int(base[0]), int(base[1:]) if len(base) > 1 else 0)
            if base_tuple <= _cp_tuple(pyver):
                return True
    return False


def write_locks(python_targets: list) -> list:
    """
    为每个目标 Python 版本生成一份**精确锁定**的依赖清单。

    为什么必须锁死：
    离线安装时 pip 仍会做依赖求解。版本区间开放时，求解器会反复回溯，
    实测在 68 个 wheel 的仓库上卡了 2 分钟没有任何产出；
    锁成 `==` 之后没有任何选择空间，秒级完成。

    之所以要按版本分别锁：contourpy / numpy 在 cp311 与 cp312+ 上的版本并不相同，
    一份全局锁会装不上其中一个。
    """
    locks_dir = VENDOR / "locks"
    locks_dir.mkdir(parents=True, exist_ok=True)
    wheels = sorted(WHEELS.glob("*.whl"))
    written = []

    for pyver, _abi in python_targets:
        pins = {}
        for whl in wheels:
            if not _wheel_matches(whl.name, pyver):
                continue
            m = _WHEEL_RE.match(whl.name)
            if not m:
                continue
            pins[m.group("name")] = m.group("ver")
        if not pins:
            continue
        target = locks_dir / f"requirements-py{pyver}.txt"
        lines = [
            f"# 自动生成：Python {pyver} 的精确依赖锁定（{len(pins)} 个包）",
            "# 由 打包.py 从 vendor/wheels 的实际 wheel 文件名推导，请勿手改。",
            "",
        ]
        for name in sorted(pins):
            lines.append(f"{name}=={pins[name]}")
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(target)
        print(f"[lock] {target.name}：{len(pins)} 个包")

    return written


def lock_for_current_python() -> Path | None:
    """挑出与当前 Python 最接近的锁文件。"""
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    exact = VENDOR / "locks" / f"requirements-py{minor}.txt"
    if exact.is_file():
        return exact
    # 退化：找主版本相同、且 abi3 兼容的
    for f in sorted((VENDOR / "locks").glob("requirements-py*.txt")):
        return f
    return None


# ====================================================================== 入口脚本规范化
def normalize_entry_scripts() -> int:
    """
    入口脚本（.cmd / .vbs）统一成 **纯 ASCII + CRLF**。

    两条硬要求，缺一不可：
    1. **纯 ASCII** —— cmd.exe 按控制台的 ANSI 代码页（中文 Windows 是 936）
       读批处理文件。文件里的 UTF-8 中文会被误解码，把 cmd 的分行切错位，
       后续命令被截成 'rrorlevel'、'rem' 之类的碎片，并报
       "nor was unexpected at this time"。
       VBScript 同理。中文界面全部交给 guide/index.html（浏览器渲染 UTF-8）。
    2. **CRLF** —— .cmd 用 LF 行尾时行为不可靠。
    """
    changed = 0
    for pattern in ("*.cmd", "*.vbs"):
        for f in HERE.rglob(pattern):
            if any(part in ("vendor", "dist", ".git") for part in f.parts):
                continue
            raw = f.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            # 非 ASCII 字符：报告出来，但不擅自改动内容
            bad = [(i + 1, ln) for i, ln in enumerate(text.splitlines())
                   if any(ord(ch) > 127 for ch in ln)]
            if bad:
                for lineno, ln in bad[:5]:
                    print(f"[ascii] ⚠ {f.relative_to(HERE)} 第 {lineno} 行含非 ASCII 字符：{ln.strip()[:60]}")
            # 行尾统一成 CRLF
            text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
            data = text.encode("utf-8")
            if data != raw:
                f.write_bytes(data)
                print(f"[crlf] {f.relative_to(HERE)} 已转为 CRLF")
                changed += 1
    return changed


# ====================================================================== 图标
def make_icon() -> bool:
    """生成一个 .ico 图标（桌面快捷方式用）。没有 Pillow 就跳过。"""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        print("[icon] 未安装 Pillow，跳过图标生成")
        return False
    assets = HERE / "assets"
    assets.mkdir(exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, size - 8, size - 8], radius=52, fill=(31, 122, 140, 255))
    # 坐标轴
    d.line([(64, 64), (64, 192)], fill=(255, 255, 255, 255), width=12)
    d.line([(64, 192), (196, 192)], fill=(255, 255, 255, 255), width=12)
    # 折线 + 数据点
    pts = [(78, 168), (114, 132), (148, 146), (186, 92)]
    d.line(pts, fill=(255, 214, 102, 255), width=13, joint="curve")
    for p in pts:
        d.ellipse([p[0] - 9, p[1] - 9, p[0] + 9, p[1] + 9], fill=(255, 255, 255, 255))
    img.save(assets / "app.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    print("[icon] 已生成 assets/app.ico")
    return True


# ====================================================================== BOM
def ensure_ps1_bom() -> int:
    """
    交付的 .ps1 必须是 UTF-8 **with BOM**。
    PS 5.1 按 ANSI(936) 读无 BOM 的 .ps1 → 中文注释和报错信息全乱码。
    """
    fixed = 0
    for ps1 in HERE.rglob("*.ps1"):
        if any(part in ("vendor", "dist", ".git") for part in ps1.parts):
            continue
        raw = ps1.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        ps1.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        print(f"[bom] 已加 BOM：{ps1.relative_to(HERE)}")
        fixed += 1
    return fixed


# ====================================================================== 打包
def build_zip(rules: list, include_wheels: bool = True) -> Path:
    DIST.mkdir(exist_ok=True)
    out = DIST / f"{PKG_NAME}-{PKG_VERSION}.zip"
    if out.exists():
        out.unlink()

    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, dirs, files in os.walk(HERE):
            rootp = Path(root)
            rel_root = rootp.relative_to(HERE)
            # 目录剪枝
            kept_dirs = []
            for d in sorted(dirs):
                rel = (rel_root / d).as_posix()
                if rel in (".git", "dist") or is_ignored(rel, rules):
                    continue
                kept_dirs.append(d)
            dirs[:] = kept_dirs

            for f in sorted(files):
                fp = rootp / f
                rel = (rel_root / f).as_posix()
                if rel.startswith(".git/"):
                    continue
                if is_ignored(rel, rules):
                    continue
                if not include_wheels and rel.startswith("vendor/wheels/"):
                    continue
                z.write(fp, rel)
                count += 1

    size = out.stat().st_size
    print(f"\n[zip] {out}")
    print(f"[zip] {count} 个文件，{size / 1024 / 1024:.1f} MB")
    print("[zip] 解压后第一层就是「启动.cmd」（扁平结构，不会套两层目录）")
    return out


# ====================================================================== 门禁
def verify_importable(zip_path: Path) -> tuple:
    """
    把交付包解压到临时目录，用**解压出来的那份**依赖真的 import 一遍。

    为什么必须这么做：
    排除规则写宽了（比如把 tools/ 写成非锚定规则，吞掉了
    vendor/site-packages/pandas/core/tools/），看 zip 的条目名发现不了，
    只有真的 import 才会炸。开发机上文件本来就在，永远看不出来。

    返回 (是否通过, 失败说明)。
    """
    tmp = Path(tempfile.mkdtemp(prefix="expviz_gate_"))
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)

        env = os.environ.copy()
        env["PYTHONPATH"] = str(tmp / "vendor" / "site-packages")
        env["MPLBACKEND"] = "Agg"
        env["PYTHONIOENCODING"] = "utf-8"

        probe = (
            "import sys\n"
            "sys.path.insert(0, r'%s')\n"
            "sys.path.insert(0, r'%s')\n"
            "import pandas, numpy, matplotlib, streamlit, openpyxl, xlrd\n"
            "import pandas.core.tools.timedeltas\n"   # 曾被误排除的那个模块
            "import theme, viz, i18n, dataio\n"
            "import pandas as pd\n"
            "df = pd.DataFrame({'a':[1.0,2.0],'b':[3.0,4.0]})\n"
            "print('IMPORT_OK')\n"
        ) % (tmp / "vendor" / "site-packages", tmp / "app")

        proc = subprocess.run([sys.executable, "-c", probe], env=env,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=str(tmp), timeout=300)
        if proc.returncode == 0 and "IMPORT_OK" in (proc.stdout or ""):
            print("[门禁] 解压后依赖可用：pandas / numpy / matplotlib / streamlit "
                  "全部 import 成功")
            return True, ""
        tail = ((proc.stderr or "") + (proc.stdout or "")).strip().splitlines()
        last = tail[-1] if tail else "（没有输出）"
        return False, f"解压出来的依赖无法 import —— 排除规则可能误伤了：{last}"
    except Exception as exc:
        return False, f"解压复检失败：{type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def verify_zip(zip_path: Path) -> bool:
    """
    交付门禁：检查**包里的产物**，而不是检查代码。

    这道门禁存在的理由：开发机上依赖是装好的，文件本来就在，
    所以「排除规则写错了」在开发机上**看不出来**，
    只有把包解压到空目录真跑一遍才会暴露。
    门禁直接对着 zip 里的条目做断言，把这类问题挡在交付之前。
    """
    problems: list[str] = []
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())

        # 1) 入口必须在第一层（不能套两层目录）
        if "启动.cmd" not in names:
            problems.append("缺少 启动.cmd（入口不在第一层）")
        if any(n.startswith("实验数据可视化工具/") for n in names):
            problems.append("包内多了一层目录，解压会套两层")

        # 2) 关键文件齐全
        for must in ["launcher.py", "app/main.py", "app/viz.py", "app/dataio.py",
                     "app/theme.py", "guide/index.html", "requirements.txt",
                     "scripts/create-shortcut.ps1", "README.md",
                     "README.zh-CN.md", "LICENSE",
                     "vendor/locks/requirements-py3.13.txt"]:
            if must not in names:
                problems.append(f"缺少 {must}")

        # 3) **原生扩展模块必须存在** —— .pyd 被误排除的话，
        #    numpy/pandas/matplotlib 在目标机上会全部导入失败
        for pkg in ("numpy", "pandas", "matplotlib"):
            pyd = [n for n in names
                   if n.startswith(f"vendor/site-packages/{pkg}/") and n.endswith(".pyd")]
            if not pyd:
                problems.append(f"vendor/site-packages/{pkg}/ 下没有 .pyd —— "
                                f"原生扩展被排除规则误伤了")

        # 4) 离线 wheel 仓库与锁文件
        wheels = [n for n in names if n.endswith(".whl")]
        if len(wheels) < 40:
            problems.append(f"离线 wheel 只有 {len(wheels)} 个，偏少")
        for v in ("3.11", "3.12", "3.13"):
            if f"vendor/locks/requirements-py{v}.txt" not in names:
                problems.append(f"缺少 py{v} 的依赖锁定文件")

        # 5) 字节码缓存：**只允许** vendor/site-packages 里的（预置依赖的预编译产物），
        #    仓库自己的字节码仍然要排除。
        #    为什么 vendor 的要留着：没有它，用户第一次启动要把 pandas / numpy /
        #    matplotlib / pyarrow 全部从源码编译一遍（实测十几秒），
        #    期间界面毫无反应，用户只会以为「双击没反应」。
        #    Docker 镜像早就为此**刻意保留**了 __pycache__，zip 却一直排除着。
        pyc = [n for n in names if n.endswith(".pyc")]
        stray_pyc = [n for n in pyc if not n.startswith("vendor/site-packages/")]
        if stray_pyc:
            problems.append(f"包里有 {len(stray_pyc)} 个不属于预置依赖的 .pyc，应排除："
                            f"{stray_pyc[:3]}")

        # 5b) **零 .exe**（需求二）+ 不带 console-script 目录
        #     .exe 是 Windows Defender 对「打包件」的判定特征之一，
        #     需求明确要求全程不生成任何 .exe。
        exe = [n for n in names if n.lower().endswith(".exe")]
        if exe:
            problems.append(f"包里有 {len(exe)} 个 .exe —— 违反「零 .exe」要求："
                            f"{exe[:3]}")
        if any(n.startswith("vendor/site-packages/bin/") for n in names):
            problems.append("包里有 pip 生成的 console-script 目录（vendor/site-packages/bin/）")

        # 5c) 不该带出打包机的绝对路径（console-script 的 shebang 会带）
        leak = []
        for n in names:
            if not n.endswith((".py", ".cmd", ".vbs", ".ps1")):
                continue
            try:
                raw = z.read(n)[:400]
            except Exception:
                continue
            if b"Anaconda" in raw or b"Anaconda3" in raw:
                leak.append(n)
        if leak:
            problems.append(f"包里有文件带着打包机的 Python 路径：{leak[:3]}")

        # 6) 入口脚本必须是纯 ASCII + CRLF
        #    （非 ASCII 会让 cmd.exe 解析错位，报 "was unexpected at this time"）
        for entry in ("启动.cmd", "启动静默.vbs"):
            if entry not in names:
                problems.append(f"缺少 {entry}")
                continue
            raw = z.read(entry)
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                problems.append(f"{entry} 不是合法 UTF-8")
                continue
            non_ascii = [ln for ln in text.splitlines()
                         if any(ord(c) > 127 for c in ln)]
            if non_ascii:
                problems.append(f"{entry} 含 {len(non_ascii)} 行非 ASCII 字符 —— "
                                f"cmd.exe 会读错行边界")
            if b"\r\n" not in raw:
                problems.append(f"{entry} 不是 CRLF 行尾")

        # 7) 体积上限（需求四：1GB 以内）
        size_mb = zip_path.stat().st_size / 1024 / 1024
        if size_mb > 1000:
            problems.append(f"包体积 {size_mb:.0f}MB 超过 1GB 上限")

        # 8) 预编译字节码必须真的能用（不只是「有几个 .pyc」）
        problems.extend(check_bytecode_in_zip(names, z))

        # 8b) 依赖自带的 tests/ 目录不能进包（.packageignore 里否定规则
        #     覆盖过 */tests/，这里反向断言它确实没漏进来）
        leaked_tests = [n for n in names
                        if "/tests/" in n or "/test/" in n]
        if leaked_tests:
            problems.append(f"包里有 {len(leaked_tests)} 个依赖自带的测试文件："
                            f"{leaked_tests[:3]}")

    # 9) **解压到空目录，真 import 一遍**
    #    这条是排除规则类 bug 的最后一道防线。
    #    真实踩过：.packageignore 里把 tools/ 写成了非锚定规则，
    #    结果 vendor/site-packages/pandas/core/tools/ 被整个吞掉，
    #    交付包里 import pandas 直接 ModuleNotFoundError ——
    #    而开发机上文件本来就在，怎么看都正常。
    #    光看 zip 里的条目名是发现不了的，必须真的 import。
    ok, detail = verify_importable(zip_path)
    if not ok:
        problems.append(detail)

    print(f"\n[门禁] 检查 {zip_path.name}")
    if problems:
        for p in problems:
            print(f"  [X] {p}")
        return False
    print(f"  [OK] 结构、原生扩展、离线依赖、预编译字节码、体积 全部通过"
          f"（{len(names)} 个条目，{size_mb:.0f}MB）")
    return True


# ====================================================================== 字节码
def prepare_bytecode() -> int:
    """
    预编译 vendor/site-packages 的字节码，并把源文件 mtime 归一到**偶数秒**。

    为什么必须做两件事：

    1) **为什么要有字节码**
       包里没有 .pyc 的话，用户第一次启动要把 pandas / numpy / matplotlib /
       pyarrow 全部从源码编译一遍（实测十几秒），期间界面毫无反应 ——
       用户只会以为「双击没反应」。
       Docker 镜像早就为此**刻意保留了** __pycache__（284MB，删了冷启动变慢），
       zip 交付包却一直把它排除掉：同一个教训只落实了一半。

    2) **为什么 mtime 必须是偶数秒**
       zip 的时间戳只有 **2 秒精度**。源文件 mtime 是奇数秒的话，解压后会差 1 秒
       （实测甚至被舍入到更晚），.pyc 头里记的源 mtime 对不上，
       Python 判定字节码过期 → **重新编译**，等于白送。
       所以先把 mtime 归一到偶数秒，再编译，字节码才扛得过 zip 往返。

    ddir 用相对路径：.pyc 里记的文件名不能带打包机的绝对路径
    （否则用户看到的报错回溯里是 F:\\expviz\\...）。
    """
    site = VENDOR / "site-packages"
    if not site.is_dir():
        print("[pyc] vendor/site-packages 不存在，跳过")
        return 0

    # 1) mtime 归一到偶数秒
    normalized = 0
    for py in site.rglob("*.py"):
        try:
            m = int(py.stat().st_mtime)
        except OSError:
            continue
        if m % 2:
            even = m - 1
            try:
                os.utime(py, (even, even))
                normalized += 1
            except OSError:
                pass
    if normalized:
        print(f"[pyc] {normalized} 个源文件的 mtime 归一到偶数秒")

    # 2) 预编译
    import compileall
    ok = compileall.compile_dir(
        str(site), quiet=1, force=False, workers=(os.cpu_count() or 1),
        ddir="vendor/site-packages",
    )
    if not ok:
        print("[pyc] ⚠ 有文件编译失败（不影响交付，但首次启动会慢一点）")

    # 3) 核对：字节码的标签必须和当前解释器一致
    tag = sys.implementation.cache_tag          # 例如 cpython-313
    n = sum(1 for _ in site.rglob(f"*.{tag}.pyc"))
    print(f"[pyc] {tag} 字节码 {n} 个"
          + ("" if n else "  ⚠ 一条都没有 —— 首次启动会变慢"))
    return n


def check_bytecode_in_zip(names: list, z: zipfile.ZipFile) -> list:
    """
    门禁：交付包里的字节码必须**真的能用**。

    断言两件事：
      1) vendor/site-packages 里有足量的 .pyc（没有就等于没预编译）；
      2) .pyc 头里记的源 mtime/size 与 zip 里那个 .py 对得上
         （对不上 = 解压后字节码过期 = 白编译）。

    这条门禁必须断言**产物**，不是断言代码 —— 规则写错了只有看 zip 才看得出来。
    """
    import struct

    problems = []
    pycs = [n for n in names if n.startswith("vendor/site-packages/") and n.endswith(".pyc")]
    if len(pycs) < 500:
        problems.append(f"包里的字节码只有 {len(pycs)} 个 —— 预置依赖没有预编译，"
                        f"用户首次启动会现编译（很慢）")

    # 抽查若干个 .py：它的 .pyc 必须存在，且记录的源 mtime/size 与 .py 一致
    pys = [n for n in names
           if n.startswith("vendor/site-packages/") and n.endswith(".py")
           and "/__pycache__/" not in n]
    checked = 0
    stale = []
    for src in pys:
        d, base = src.rsplit("/", 1)
        stem = base[:-3] if base.endswith(".py") else base
        cache = f"{d}/__pycache__/{stem}.{sys.implementation.cache_tag}.pyc"
        if cache not in names:
            continue                       # 这个 .py 可能属于被剪掉的 tests/ 目录
        checked += 1
        if checked > 200:                 # 抽查 200 个足够暴露系统性问题
            break
        head = z.read(cache)[:16]
        if len(head) < 16:
            stale.append(cache)
            continue
        mtime = struct.unpack("<I", head[8:12])[0]
        size = struct.unpack("<I", head[12:16])[0]
        info = z.getinfo(src)
        want = int(time.mktime(info.date_time + (0, 0, -1)))
        if size != info.file_size or abs(mtime - want) > 1:
            stale.append(f"{cache}（记的 mtime={mtime} size={size}，"
                         f"实际 mtime={want} size={info.file_size}）")
    if stale:
        problems.append(f"有 {len(stale)} 个字节码和源文件对不上（解压后会失效）："
                        f"{stale[:3]}")
    if checked == 0:
        problems.append("包里的字节码一个都对不上源文件 —— 预编译没生效")
    return problems


# ====================================================================== 主流程
def main() -> int:
    ap = argparse.ArgumentParser(description="打包实验数据可视化工具")
    ap.add_argument("--all", action="store_true",
                    help="wheelhouse + 预置依赖 + zip")
    ap.add_argument("--wheelhouse", action="store_true", help="只构建离线依赖仓库")
    ap.add_argument("--deps", action="store_true",
                    help="只构建预置依赖树 vendor/site-packages/（按当前 Python 版本）")
    ap.add_argument("--zip", action="store_true", help="只打 zip")
    ap.add_argument("--platforms", nargs="*", default=["win_amd64"],
                    help="目标平台，默认 win_amd64")
    ap.add_argument("--no-wheels", action="store_true", help="打包时不带离线依赖")
    ap.add_argument("--py", nargs="*", default=None, help="目标 Python 版本，如 3.11 3.12")
    args = ap.parse_args()

    if not (args.all or args.wheelhouse or args.deps or args.zip):
        args.all = True

    py_targets = PY_TARGETS
    if args.py:
        wanted = set(args.py)
        py_targets = [t for t in PY_TARGETS if t[0] in wanted] or PY_TARGETS

    if args.all or args.wheelhouse:
        build_wheelhouse(args.platforms, py_targets)
    write_locks(py_targets)
    make_icon()
    ensure_ps1_bom()
    normalize_entry_scripts()
    if args.all or args.deps:
        # 预置依赖树：按**当前** Python 版本装（开发机是 3.13）。
        # 目标机版本不同的话，启动器会用 vendor/wheels/ 现场装一次。
        if not build_deps():
            print("\n[deps] 预置依赖构建失败 —— 请检查 vendor/wheels/ 是否已构建。")
            return 1
    if args.all or args.zip:
        rules = collect_rules()
        prepare_bytecode()
        out = build_zip(rules, include_wheels=not args.no_wheels)
        if not verify_zip(out):
            print("\n[门禁] 未通过 —— 这个包不要发出去。")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
