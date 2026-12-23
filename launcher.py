#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
启动器：环境检测 → 依赖准备 → 启动 Streamlit → 打开浏览器。

三条硬性设计：
1. **只用标准库**。即使 streamlit 没装、依赖没就位，本文件依然能跑起来给用户做引导。
   （第三方依赖只在真正要跑 App 时才需要。）
2. **全程不弹 PowerShell / 命令行窗口**。Windows 下子进程一律 CREATE_NO_WINDOW，
   桌面快捷方式走 pythonw.exe。
3. **失败必留痕**。任何一步都写 logs/launcher.log；界面卡住时用户能直接看到日志。

用法：
    python launcher.py --first-run   # 双击脚本进入（首次会显示引导）
    python launcher.py --silent      # 桌面快捷方式进入（不引导、不提问）
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# app/ 里的模块（i18n / userconf）与界面共用同一份状态文件
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))

import i18n
import userconf

# --------------------------------------------------------------------- 路径
HERE = Path(__file__).resolve().parent          # 永远用 __file__ 推导，不写死盘符
APP_DIR = HERE / "app"
VENDOR = HERE / "vendor"
WHEELS = VENDOR / "wheels"
# 运行时依赖装在这里。目录名**必须含 "site-packages"**：
# Streamlit 判断自己是不是「开发模式」靠的就是安装路径里有没有 site-packages /
# dist-packages 字样（streamlit/config.py 的 _global_development_mode）。
# 认成开发模式的话，它会拒绝 --server.port（直接 RuntimeError 起不来），
# 还会把 CORS 放宽成 Access-Control-Allow-Origin: *。这里用标准安装路径避免这两件事。
PYLIBS = VENDOR / "site-packages"
GUIDE_DIR = HERE / "guide"
LOG_DIR = HERE / "logs"
LOG_FILE = LOG_DIR / "launcher.log"
STATE_FILE = HERE / ".state.json"
REQUIREMENTS = HERE / "requirements.txt"

APP_PORT_PREFERRED = 8501
GUIDE_PORT_PREFERRED = 8799
BOOT_PORT_PREFERRED = 8798
BOOT_ACK_TIMEOUT = 12        # 秒；等浏览器页面拿到应用地址并跳转
STREAMLIT_TIMEOUT = 90          # 秒；超时就当失败处理，不静默退出（对应 H12）
PIP_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"

REQUIRED_PACKAGES = ["streamlit", "pandas", "numpy", "matplotlib", "openpyxl"]


# --------------------------------------------------------------------- 日志
def fix_console_encoding() -> None:
    """
    让 Windows 控制台正确显示中文。

    为什么不写在 .cmd 里用 chcp：
    cmd.exe 读批处理文件时用的是控制台 ANSI 代码页，
    文件中途改代码页不会可靠地改变后续行的解析方式（见 A10 那类坑）。
    入口脚本因此保持纯 ASCII，把这件事放到 Python 里做 —— 影响面小、可控。
    """
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def log(msg: str) -> None:
    """所有状态转换都写一行日志。卡住的脚本，日志会停在某一行不动。"""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        pass


def logt(key: str, lang: str = "zh", **kwargs) -> None:
    """按当前语言写一行日志。"""
    log(i18n.tr(key, lang, **kwargs))


# 当前语言。状态文件里存过就用存的，否则按系统语言推断（Windows 读
# GetUserDefaultUILanguage，POSIX 读 LC_ALL/LANG）。
lang = "zh"


def current_lang() -> str:
    """刷新并返回当前语言。所有取文案的地方都走这里，避免各处自己猜。"""
    global lang
    try:
        lang = userconf.get_lang()
    except Exception:
        lang = "zh"
    return lang


def read_state() -> dict:
    return userconf.load_state()


def write_state(state: dict) -> None:
    userconf.save_state(state)


def tail_log(n: int = 200) -> str:
    try:
        lines = LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
        return "\n".join(lines[-n:])
    except Exception:
        return ""


# --------------------------------------------------------------------- 环境探测
def python_info() -> dict:
    return {
        "version": platform.python_version(),
        "executable": sys.executable,
        "ok": sys.version_info >= (3, 9),
        "platform": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
    }


def _child_env() -> dict:
    """给子进程准备环境：把离线依赖挂到 PYTHONPATH，matplotlib 走无窗口后端。"""
    env = os.environ.copy()
    parts = [str(PYLIBS)]
    if env.get("PYTHONPATH"):
        parts.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(parts)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["MPLBACKEND"] = "Agg"
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    env["STREAMLIT_SERVER_HEADLESS"] = "true"
    env["STREAMLIT_BROWSER_OPEN"] = "false"
    return env


def deps_ready() -> dict:
    """检查依赖是否就位。区分「没装」和「读不到」——不能把读不到当成有。"""
    code = (
        "import json,sys\n"
        "mods={'streamlit':'streamlit','pandas':'pandas','numpy':'numpy',"
        "'matplotlib':'matplotlib','openpyxl':'openpyxl'}\n"
        "out={}\n"
        "for k,m in mods.items():\n"
        "    try:\n"
        "        mod=__import__(m); out[k]=getattr(mod,'__version__','?')\n"
        "    except Exception as e:\n"
        "        out[k]=None\n"
        "print(json.dumps(out))\n"
    )
    try:
        r = subprocess.run([sys.executable, "-c", code], env=_child_env(),
                           capture_output=True, timeout=120)
        if r.returncode != 0:
            return {"ok": False, "detail": r.stderr.decode("utf-8", "ignore")[-300:]}
        data = json.loads(r.stdout.decode("utf-8", "ignore").strip().splitlines()[-1])
        missing = [k for k, v in data.items() if not v]
        return {"ok": not missing, "versions": data, "missing": missing}
    except Exception as exc:
        return {"ok": False, "detail": f"{type(exc).__name__}: {exc}"}


def wheels_available() -> bool:
    if not WHEELS.is_dir():
        return False
    return any(WHEELS.glob("*.whl"))


def lock_file() -> Optional[Path]:
    """
    挑出与当前 Python 版本**完全一致**的精确锁定依赖清单。

    锁文件由 打包.py 从实际 wheel 文件名推导而来。
    版本区间开放时 pip 会做依赖回溯，离线安装会长时间卡住；
    锁成 == 之后没有任何选择空间。

    **找不到精确匹配就返回 None，绝不退化到别的版本的锁。**
    退化看着像「有回退总比没有强」，实际后果是：
    Python 3.10 拿到 3.11 的锁 → pip 装不上（wheel 的 cp 标签对不上），
    用户卡在「明明有离线包却装不出来」上，比直接说「你这个版本要走联网安装」糟糕得多。
    返回 None 时，上层会改用开放版本清单 + 在线镜像。
    """
    locks = VENDOR / "locks"
    if not locks.is_dir():
        return None
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    exact = locks / f"requirements-py{minor}.txt"
    return exact if exact.is_file() else None


def offline_supported() -> bool:
    """当前 Python 版本有没有预置的离线依赖（锁文件 + wheel 都在本地）。"""
    return lock_file() is not None and wheels_available()


def offline_versions() -> list:
    """
    包内预置了哪些 Python 版本的离线依赖。

    事实源只有一处：锁文件目录本身。
    （不在界面上写死「3.11–3.13」—— 那个数字一改，界面就会开始说谎。
      这和 H3「一个概念只能有一个来源」是同一条纪律。）
    """
    locks = VENDOR / "locks"
    if not locks.is_dir():
        return []
    out = []
    for f in sorted(locks.glob("requirements-py*.txt")):
        m = re.search(r"requirements-py(\d+\.\d+)\.txt$", f.name)
        if m:
            out.append(m.group(1))
    return out


def free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_alive(port: int, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True          # 有响应就算活着
    except Exception:
        return False


def port_busy(port: int) -> bool:
    """
    端口有没有被占（被占 = 可能有我们的 App 在跑）。

    为什么不用 connect 去探：
    本机防火墙把连向**空端口**的 SYN 直接丢掉而不是回绝，实测 connect 要**等满超时**
    （空端口 0.25 秒超时 × 12 个端口 = 3.1 秒）。而 bind 一个没人监听的端口是
    **瞬时**的（实测 12 个端口 0.002 秒）。

    为什么这里**不设** SO_REUSEADDR：
    Windows 上 SO_REUSEADDR 允许抢占正在监听的端口，会把「被占」误判成「没被占」。

    实测踩过的坑（启动慢 18 秒的直接原因）：
    以前 already_running() 对 12 个端口逐个发 HTTP 探活，空端口要等满 1.5 秒超时，
    12 × 1.5 = 18.1 秒纯死等。而桌面快捷方式走 pythonw.exe（**没有控制台窗口**），
    这 18 秒屏幕上什么都不显示，用户只会以为「双击打不开」。
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return False
        except OSError:
            return True


# --------------------------------------------------------------------- 依赖安装
class Installer:
    """后台安装依赖，并把实时输出写进缓冲，供界面轮询。"""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.lines: list[str] = []
        self.running = False
        self.done = False
        self.ok = False
        self.thread = None

    def _emit(self, text: str) -> None:
        with self.lock:
            self.lines.append(text.rstrip())
            if len(self.lines) > 400:
                self.lines = self.lines[-400:]

    def status(self) -> dict:
        with self.lock:
            return {
                "running": self.running,
                "done": self.done,
                "ok": self.ok,
                "tail": "\n".join(self.lines[-40:]),
            }

    def start(self, allow_online: bool = True) -> None:
        with self.lock:
            if self.running:
                return
            self.running = True
            self.done = False
            self.ok = False
        self.thread = threading.Thread(target=self._run, args=(allow_online,), daemon=True)
        self.thread.start()

    def _pip(self, args: list, tag: str) -> bool:
        cmd = [sys.executable, "-m", "pip", *args]
        self._emit(f"$ pip {' '.join(args[:4])} ...   [{tag}]")
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    env=_child_env(), cwd=str(HERE))
        except Exception as exc:
            self._emit(i18n.tr("log_pip_start_fail", lang, err=exc))
            return False
        assert proc.stdout is not None
        for raw in proc.stdout:
            self._emit(raw.decode("utf-8", "ignore"))
        rc = proc.wait()
        self._emit(i18n.tr("log_pip_rc", lang, tag=tag, rc=rc))
        return rc == 0

    def _run(self, allow_online: bool) -> None:
        try:
            # 优先用**精确锁定**的依赖清单：版本区间开放时 pip 会反复回溯，
            # 实测在离线仓库上会长时间没有任何产出；锁成 == 之后秒级完成。
            req = lock_file()
            base = ["install", "--upgrade", "--ignore-installed",
                    "--target", str(PYLIBS), "--disable-pip-version-check"]
            ok = False
            if req is not None:
                # 有与当前 Python **完全匹配**的锁 → 优先走离线
                self._emit(i18n.tr("log_dep_list", lang, name=req.name))
                if wheels_available():
                    self._emit(i18n.tr("log_found_wheels", lang, path=WHEELS))
                    ok = self._pip(base + ["--no-index", "--find-links", str(WHEELS),
                                           "-r", str(req)], i18n.tr("log_tag_offline", lang))
                    if not ok and allow_online:
                        self._emit(i18n.tr("log_offline_fail", lang))
                        ok = self._pip(base + ["-i", PIP_MIRROR, "-r", str(req)],
                                       i18n.tr("log_tag_online", lang))
                elif allow_online:
                    self._emit(i18n.tr("log_no_wheels", lang))
                    ok = self._pip(base + ["-i", PIP_MIRROR, "-r", str(req)],
                                   i18n.tr("log_tag_online", lang))
            elif allow_online:
                # 当前 Python 版本没有预置锁（离线依赖只覆盖 3.11–3.13）。
                # 这时硬走离线必失败：wheel 的 cp 标签对不上（cp313 的包装不进 3.10），
                # 用户只会看到「明明有离线包却装不出来」。直接改走在线。
                self._emit(i18n.tr("log_dep_list", lang, name=REQUIREMENTS.name))
                vers = " / ".join(offline_versions())
                if not vers:
                    vers = "无" if lang == "zh" else "none"
                self._emit(i18n.tr("log_no_exact_lock", lang, v=vers))
                ok = self._pip(base + ["-i", PIP_MIRROR, "-r", str(REQUIREMENTS)],
                               i18n.tr("log_tag_online", lang))
            else:
                ok = False
                self._emit(i18n.tr("log_no_install", lang))
        except Exception as exc:
            self._emit(i18n.tr("log_install_err", lang,
                              err=f"{type(exc).__name__}: {exc}"))
            ok = False
        finally:
            if ok:
                n = strip_executables()
                if n:
                    self._emit(i18n.tr("log_strip_msg", lang, n=n))
                    logt("log_strip_exe", lang, n=n)
            with self.lock:
                self.running = False
                self.done = True
                self.ok = bool(ok)
            logt("log_install_ok" if ok else "log_install_fail", lang)


def strip_executables() -> int:
    """
    删掉 pip 生成的 console-script 启动器（.exe）。

    为什么需要：`pip install --target` 会在 <target>/bin 下放一堆
    streamlit.exe / f2py.exe 之类的启动器（每个约 105KB）。
    本工具一律用 `python -m streamlit` 调用，从不使用这些启动器，
    而需求明确要求「全程不生成任何 .exe 格式文件」——
    留着它们既没用，又会让「零 exe」这个承诺变成空话。

    只删 PYLIBS 目录下的 .exe，其它一律不动。
    """
    removed = 0
    if not PYLIBS.is_dir():
        return 0
    for exe in PYLIBS.rglob("*.exe"):
        try:
            exe.unlink()
            removed += 1
        except Exception:
            pass
    return removed


# --------------------------------------------------------------------- 启动 App
class AppRunner:
    def __init__(self, preferred_port: int = APP_PORT_PREFERRED) -> None:
        self.proc = None
        self.port = None
        self.error = ""
        # 测试用独立端口：别去抢用户正在用的 8501，
        # 免得测试连上了人家自己开的实例，等于什么都没测。
        self.preferred_port = preferred_port

    def already_running(self) -> int | None:
        # 先用 bind 瞬间筛掉没人监听的端口，只对**被占**的端口做 HTTP 探活。
        # 以前是对 12 个端口逐个发 HTTP：空端口要等满 1.5 秒超时 = 18 秒死等，
        # 而快捷方式走 pythonw（无控制台），这 18 秒屏幕完全空白 → 用户以为打不开。
        for port in range(self.preferred_port, self.preferred_port + 12):
            if not port_busy(port):
                continue                       # 没人监听，连探都不用探
            if port_alive(port, timeout=0.8):
                return port
        return None

    def stop(self, timeout: float = 10.0) -> None:
        """
        停掉**自己起的** App 进程。

        正常流程不调用它（App 就是要一直开着，用户关浏览器不影响它）；
        测试必须调用 —— 否则测试跑完会在后台留一个 Streamlit 僵尸进程，
        占着端口和内存，下一次测试还会连上这个僵尸，测了个寂寞。
        """
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=timeout)
        except Exception:
            pass

    def start(self) -> bool:
        existing = self.already_running()
        if existing:
            self.port = existing
            logt("log_app_running", lang, port=existing)
            return True
        if not deps_ready().get("ok"):
            self.error = i18n.tr("err_deps_not_ready", lang)
            return False
        port = free_port(self.preferred_port)
        cmd = [
            sys.executable, "-m", "streamlit", "run", str(APP_DIR / "main.py"),
            "--server.port", str(port),
            "--server.address", "127.0.0.1",
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
            # 显式关掉开发模式：即使依赖被挪到别处，也不会和 server.port 打架，
            # 更不会把 CORS 放宽成 "*"。
            "--global.developmentMode=false",
        ]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # 关键：子进程输出必须留痕。丢进 DEVNULL 的话，
        # 启动失败时屏幕上什么都不剩，日志里也查不到原因（H12）。
        app_log = LOG_DIR / "streamlit.log"
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            fh = app_log.open("a", encoding="utf-8", errors="ignore")
        except Exception:
            fh = subprocess.DEVNULL
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(HERE), env=_child_env(),
                                         stdout=fh, stderr=subprocess.STDOUT, **kwargs)
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"
            logt("log_app_exited", lang, code="-", log=LOG_DIR / "streamlit.log")
            return False
        self.port = port
        logt("log_app_up", lang, port=port)

        deadline = time.time() + STREAMLIT_TIMEOUT
        while time.time() < deadline:
            if port_alive(port):
                logt("log_app_ready", lang, port=port)
                return True
            if self.proc.poll() is not None:
                self.error = i18n.tr("log_app_exited", lang,
                                  code=self.proc.returncode,
                                  log=LOG_DIR / "streamlit.log")
                log(self.error)
                # 把日志尾巴也写进 launcher.log，方便用户直接在界面里看到原因
                try:
                    tail = (LOG_DIR / "streamlit.log").read_text(
                        encoding="utf-8", errors="ignore").splitlines()[-25:]
                    for line in tail:
                        log("  | " + line)
                except Exception:
                    pass
                return False
            time.sleep(0.6)
        self.error = i18n.tr("log_app_timeout", lang, n=STREAMLIT_TIMEOUT)
        log(self.error)
        return False

    def open_browser(self) -> None:
        if self.port:
            url = f"http://127.0.0.1:{self.port}"
            try:
                webbrowser.open(url)
                logt("log_browser_opened", lang, url=url)
            except Exception as exc:
                logt("log_open_fail", lang, err=exc, url=url)


# --------------------------------------------------------------------- 桌面快捷方式
def desktop_dir() -> Path:
    home = Path.home()
    for rel in ("Desktop", "桌面"):
        p = home / rel
        if p.is_dir():
            return p
    return home


def shortcut_script() -> Path:
    return HERE / "scripts" / "create-shortcut.ps1"


def create_shortcut() -> tuple[bool, str]:
    """
    创建桌面快捷方式。

    Windows：用隐藏的 PowerShell 调 WScript.Shell 建 .lnk，目标指向 pythonw.exe（不弹黑窗）。
    其它系统：在桌面放一个 .sh 并设可执行位。
    快捷方式带 --silent：再点它不会再弹任何问题（对应需求四）。
    """
    base_name = i18n.tr("shortcut_name", lang)
    target_name = f"{base_name}.lnk" if os.name == "nt" else f"{base_name}.sh"
    dest = desktop_dir() / target_name

    if os.name != "nt":
        body = (
            "#!/bin/sh\n"
            f'exec "{sys.executable}" "{HERE / "launcher.py"}" --silent\n'
        )
        try:
            dest.write_text(body, encoding="utf-8")
            dest.chmod(0o755)
            return True, str(dest)
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    ps1 = shortcut_script()
    if not ps1.is_file():
        return False, i18n.tr("log_missing_script", lang, name=ps1)
    env = os.environ.copy()
    env["EXPVIZ_LNK_PATH"] = str(dest)
    env["EXPVIZ_PYTHONW"] = str(Path(sys.executable).with_name("pythonw.exe"))
    env["EXPVIZ_LAUNCHER"] = str(HERE / "launcher.py")
    env["EXPVIZ_WORKDIR"] = str(HERE)
    env["EXPVIZ_ICON"] = str(HERE / "assets" / "app.ico")
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-File", str(ps1)],
            env=env, capture_output=True, timeout=90, **kwargs)
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    out = (proc.stdout or b"").decode("utf-8", "ignore").strip()
    err = (proc.stderr or b"").decode("utf-8", "ignore").strip()
    if proc.returncode != 0:
        return False, i18n.tr("log_rc", lang, rc=proc.returncode, detail=err or out)
    if not dest.exists():
        return False, i18n.tr("log_no_shortcut", lang, detail=out or err)
    return True, str(dest)


# --------------------------------------------------------------------- 引导页
GUIDE_HTML = HERE / "guide" / "index.html"

# 每次启动引导页生成一个一次性随机 token。
#
# 为什么需要：引导页跑在 127.0.0.1 的某个端口上，浏览器里打开的**任何**网页
# 都能往这个端口发 POST（浏览器允许发，只是读不到响应）。没有保护的话，
# 别人家的网页就能替用户点「装依赖」「建快捷方式」「启动」。
#
# 三道防线：
#   1. Host 必须是 127.0.0.1/localhost —— 挡 DNS rebinding
#   2. Origin 必须是自己 —— 挡跨站
#   3. 写操作必须带一次性 token —— 就算前两道被绕过也猜不到
# 另外页面用自定义 header 传 token，跨源请求会先触发 CORS 预检（OPTIONS），
# 本服务器不支持 OPTIONS，预检直接失败，浏览器根本不会把 POST 发出去。
GUIDE_TOKEN = ""
TOKEN_HEADER = "X-Expviz-Token"
TOKEN_PLACEHOLDER = "__EXPVIZ_TOKEN__"

STATE = {
    "phase": "idle",        # idle | checking | need_deps | ready | launching | running | error
    "message": "",
    "shortcut": False,
    "port": None,
    "installing": False,
}


class GuideHandler(BaseHTTPRequestHandler):
    server_version = "ExpVizGuide/1.0"

    def log_message(self, fmt, *args):        # 静音，别把引导页的访问日志刷满
        pass

    # -- 访问控制 -------------------------------------------------
    def _host_ok(self) -> bool:
        """Host 必须是本机。挡掉 DNS rebinding（把 evil.com 解析到 127.0.0.1）。"""
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):            # IPv6 字面量 [::1]:8799
            return host.split("]")[0] + "]" in ("[::1]",)
        return host.split(":")[0] in ("127.0.0.1", "localhost")

    def _origin_ok(self) -> bool:
        """Origin 只能是自己。没有 Origin（curl 等）放行 —— 写操作另有 token 兜底。"""
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin or origin == "null":
            return True
        try:
            host = urllib.parse.urlsplit(origin).hostname or ""
        except Exception:
            return False
        return host in ("127.0.0.1", "localhost")

    def _token_ok(self) -> bool:
        got = self.headers.get(TOKEN_HEADER) or ""
        return bool(GUIDE_TOKEN) and compare_digest(got, GUIDE_TOKEN)

    def _forbidden(self) -> None:
        self._json({"error": "forbidden"}, 403)

    # -- 工具 ---------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj: dict, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _html(self, text: str, code: int = 200) -> None:
        self._send(code, text.encode("utf-8"), "text/html; charset=utf-8")

    # -- 路由 ---------------------------------------------------
    def do_GET(self):                        # noqa: N802
        if not (self._host_ok() and self._origin_ok()):
            self._forbidden()
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            try:
                # 把一次性 token 注入页面：页面自己就知道该带哪个 header，
                # 用户手动打开 http://127.0.0.1:8799/ 时也能正常用。
                html = GUIDE_HTML.read_text(encoding="utf-8")
                html = html.replace(TOKEN_PLACEHOLDER, GUIDE_TOKEN or "")
                self._html(html)
            except Exception as exc:
                self._html(i18n.tr("guide_html_missing", lang, err=exc), 500)
            return
        if path == "/api/status":
            self._json(build_status())
            return
        if path == "/api/log":
            self._send(200, tail_log(300).encode("utf-8"), "text/plain; charset=utf-8")
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self):                       # noqa: N802
        # 写操作必须三道防线全过：Host 本机 + Origin 本机 + 一次性 token。
        if not (self._host_ok() and self._origin_ok()):
            self._forbidden()
            return
        if not self._token_ok():
            self._json({"error": "bad token"}, 403)
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/install":
            installer.start(allow_online=True)
            STATE["phase"] = "need_deps"
            STATE["message"] = i18n.tr("guide_installing", lang)
            self._json({"ok": True})
            return
        if path == "/api/shortcut":
            ok, detail = create_shortcut()
            if ok:
                STATE["shortcut"] = True
                STATE["message"] = i18n.tr("guide_shortcut_ok", lang, path=detail)
                logt("log_shortcut_ok", lang, path=detail)
            else:
                STATE["message"] = i18n.tr("guide_shortcut_fail", lang, detail=detail)
                logt("log_shortcut_fail", lang, detail=detail)
            self._json({"ok": ok, "detail": detail})
            return
        if path == "/api/launch":
            STATE["phase"] = "launching"
            self._json({"ok": True})
            threading.Thread(target=do_launch, daemon=True).start()
            return
        if path == "/api/quit":
            self._json({"ok": True})
            threading.Thread(target=shutdown, daemon=True).start()
            return
        self._json({"error": "not found"}, 404)


def build_status() -> dict:
    st = read_state()
    info = python_info()
    deps = deps_ready()
    inst = installer.status()
    phase = STATE["phase"]
    if not info["ok"]:
        phase = "error"
    elif phase in ("idle", "checking"):
        phase = "ready" if deps.get("ok") else "need_deps"
    return {
        "phase": phase,
        "message": STATE["message"],
        "lang": current_lang(),
        "python": info,
        "deps": deps,
        "installing": inst["running"],
        "install_done": inst["done"],
        "install_ok": inst["ok"],
        "install_tail": inst["tail"],
        "offline_wheels": wheels_available(),
        # 「包里有离线 wheel」和「**当前这个** Python 版本能离线装」是两件事：
        # 离线依赖只覆盖 3.11–3.13，3.9/3.10/3.14 的机器上包里有 wheel，
        # 但没有匹配的锁，安装器会改走在线 —— 界面必须说清是哪一种，
        # 否则离线环境里的用户会看到「无需联网」然后卡死在下载上。
        "offline_supported": offline_supported(),
        "offline_versions": offline_versions(),
        "shortcut": bool(STATE["shortcut"] or st.get("shortcut_created")),
        "first_run_done": bool(st.get("first_run_done")),
        "port": STATE["port"],
        "app_dir": str(HERE),
        "log_path": str(LOG_FILE),
    }


installer = Installer()
app_runner = AppRunner()
guide_server: ThreadingHTTPServer | None = None


def mark_running(port: int) -> None:
    """
    记录「已启动」状态。

    首次引导标记 + 端口，必须在**所有**启动路径上写：
    引导页点「启动」、桌面快捷方式静默启动、首次完成后再双击脚本。
    漏掉任何一条，就会出现「明明用过了，下次还弹引导页」。
    """
    st = read_state()
    st["first_run_done"] = True
    st["last_port"] = int(port)
    if STATE.get("shortcut"):
        st["shortcut_created"] = True
    write_state(st)


def do_launch() -> None:
    ok = app_runner.start()
    if ok:
        STATE["port"] = app_runner.port
        STATE["phase"] = "running"
        STATE["message"] = i18n.tr("guide_running_msg", lang,
                                   url=f"http://127.0.0.1:{app_runner.port}")
        logt("log_app_started", lang, url=f"http://127.0.0.1:{app_runner.port}")
        app_runner.open_browser()
        mark_running(app_runner.port)
        threading.Thread(target=shutdown_after_delay, args=(25,), daemon=True).start()
    else:
        STATE["phase"] = "error"
        STATE["message"] = i18n.tr("err_launch_failed", lang, detail=app_runner.error)
        logt("err_launch_failed", lang, detail=app_runner.error)


def shutdown_after_delay(seconds: int) -> None:
    """启动成功后等一会儿，把引导页关掉（窗口不常驻在用户面前）。"""
    time.sleep(seconds)
    shutdown()


def shutdown() -> None:
    """
    关闭引导页服务器，**并把全局变量置空**。

    置空这一步不能省：
    run_guide() 里是 `while guide_server is not None: time.sleep(1)`，
    只调 server.shutdown() 停的是 serve_forever 循环，guide_server 仍然非 None，
    循环永远转下去 —— 浏览器里的引导页早就关了，launcher 进程却还赖着不走，
    从 启动.cmd 进来时那个黑窗口就一直不关。

    server_close() 也要调：shutdown() 只让循环退出，监听套接字还开着，
    端口一直被占着，下次启动只能换端口。
    """
    global guide_server
    srv, guide_server = guide_server, None
    if srv is not None:
        try:
            srv.shutdown()
        except Exception:
            pass
        try:
            srv.server_close()
        except Exception:
            pass


# --------------------------------------------------------------------- 启动中页面
# 桌面快捷方式走 pythonw.exe —— **没有控制台窗口**。
# 应用从启动到就绪要几秒（首次还要准备依赖），这段时间屏幕上什么都不显示，
# 用户只会以为「双击打不开」。
# 所以静默模式先开一个浏览器页面报进度，就绪后自动跳到应用。
BOOT_HTML = HERE / "guide" / "boot.html"
BOOT_STRINGS_PLACEHOLDER = "__EXPVIZ_BOOT_STRINGS__"
BOOT_KEYS = ("boot_title", "boot_sub", "boot_starting", "boot_wait_hint",
             "boot_ready", "boot_failed", "boot_failed_hint", "boot_open", "boot_foot")


class BootPage:
    """静默模式下的「正在启动」页面：一个页面 + 一个状态接口。"""

    def __init__(self) -> None:
        self.phase = "starting"      # starting | running | error
        self.message = ""
        self.url = ""
        self.acked = False            # 页面已经拿到「就绪」状态，准备跳转
        self.server: ThreadingHTTPServer | None = None
        self.port: int | None = None

    def strings(self) -> dict:
        """文案从 app/i18n.py 取 —— 界面文案只有一个来源，不在 HTML 里写死。"""
        return {k: i18n.tr(k, lang) for k in BOOT_KEYS}

    def state(self) -> dict:
        return {"phase": self.phase, "message": self.message, "url": self.url}

    def start(self) -> str:
        self.port = free_port(BOOT_PORT_PREFERRED)
        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), BootHandler)
        self.server.daemon_threads = True
        # handler 从 **server 实例**上取自己那个 BootPage，不读模块级单例 ——
        # 否则测试里另建的实例，状态根本传不到 handler（状态永远停在 starting）。
        self.server.page = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.port}/?lang={lang}"

    def set_running(self, url: str) -> None:
        self.phase = "running"
        self.url = url
        self.message = ""

    def set_error(self, message: str) -> None:
        self.phase = "error"
        self.message = message

    def wait_ack(self, timeout: float) -> bool:
        """等页面拿到「就绪」状态。返回 False 表示页面没接上（浏览器被拦/被关）。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.acked:
                return True
            time.sleep(0.2)
        return False

    def shutdown(self) -> None:
        srv, self.server = self.server, None
        if srv is not None:
            for fn in (srv.shutdown, srv.server_close):
                try:
                    fn()
                except Exception:
                    pass


class BootHandler(BaseHTTPRequestHandler):
    server_version = "ExpVizBoot/1.0"

    def log_message(self, fmt, *args):        # 静音
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, obj: dict, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):                        # noqa: N802
        page = getattr(self.server, "page", None)
        if page is None:
            self._json({"error": "not ready"}, 503)
            return
        host = (self.headers.get("Host") or "").strip().lower()
        if host.split(":")[0] not in ("127.0.0.1", "localhost"):
            self._json({"error": "forbidden"}, 403)
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            try:
                html = BOOT_HTML.read_text(encoding="utf-8")
                html = html.replace(BOOT_STRINGS_PLACEHOLDER,
                                    json.dumps(page.strings(), ensure_ascii=False))
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            except Exception as exc:
                self._send(500, f"boot page missing: {exc}".encode("utf-8"),
                           "text/plain; charset=utf-8")
            return
        if path == "/api/boot-state":
            st = page.state()
            # ack=1 = 页面收到了状态。就绪时记一笔：launcher 据此知道浏览器已经拿到地址，
            # 可以安全地把启动中页面关掉（否则用户会停在空白页上）。
            if "ack=1" in self.path and st["phase"] in ("running", "error"):
                page.acked = True
            self._json(st)
            return
        self._json({"error": "not found"}, 404)


boot_page = BootPage()


# --------------------------------------------------------------------- 主流程
def run_guide() -> None:
    """首次启动的引导流程：检测 → 装依赖 → 问快捷方式 → 启动。"""
    global guide_server, GUIDE_TOKEN
    log(i18n.tr("log_sep", lang))
    logt("log_guide_start", lang)

    info = python_info()
    logt("log_python", lang, v=info["version"], exe=info["executable"])
    if not info["ok"]:
        STATE["phase"] = "error"
        STATE["message"] = i18n.tr("err_python_low", lang)
        logt("log_python_low", lang)

    deps = deps_ready()
    if deps.get("ok"):
        logt("log_deps_ready", lang, v=deps.get("versions"))
    else:
        logt("log_deps_missing", lang, v=deps.get("missing"))
        STATE["phase"] = "need_deps"
        STATE["message"] = i18n.tr("log_deps_need", lang)

    port = free_port(GUIDE_PORT_PREFERRED)
    # 一次性 token：写操作（装依赖 / 建快捷方式 / 启动）必须带上它
    GUIDE_TOKEN = secrets.token_urlsafe(24)
    guide_server = ThreadingHTTPServer(("127.0.0.1", port), GuideHandler)
    guide_server.daemon_threads = True
    # 把当前语言带给引导页（页面自身也能手动切换）
    url = f"http://127.0.0.1:{port}/?lang={lang}"
    logt("log_guide_url", lang, url=url)

    threading.Thread(target=guide_server.serve_forever, daemon=True).start()
    try:
        webbrowser.open(url)
    except Exception as exc:
        logt("log_guide_open_fail", lang, err=exc, url=url)
        print(i18n.tr("log_guide_manual", lang, url=url))

    # 引导页自己会在就绪后关掉；这里兜底。
    # 退出条件是 guide_server 被 shutdown() 置空 —— 所以 shutdown() 一定要置空，
    # 否则这个 while 永远转下去，launcher 进程赖着不走（黑窗口不关）。
    try:
        while guide_server is not None:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        shutdown()


def run_silent() -> None:
    """
    桌面快捷方式进入：不引导、不提问，直接把应用拉起来。

    但**必须有可见反馈**：这条路径走 pythonw.exe，**没有控制台窗口**。
    原来这里从头到尾一声不吭地启动，用户双击之后屏幕空白几十秒，
    只会以为「双击打不开」（实测：光端口扫描就白等 18 秒）。
    所以先开一个「正在启动」页面，就绪后自动跳到应用。
    """
    log("=" * 60)
    logt("log_silent_start", lang)

    page_url = ""
    try:
        page_url = boot_page.start()
    except Exception as exc:
        logt("log_boot_page_fail", lang, err=f"{type(exc).__name__}: {exc}")
    if page_url:
        try:
            webbrowser.open(page_url)
        except Exception as exc:
            logt("log_boot_open_fail", lang, err=f"{type(exc).__name__}: {exc}")

    ok = app_runner.start()
    try:
        if ok:
            STATE["port"] = app_runner.port
            STATE["phase"] = "running"
            app_url = f"http://127.0.0.1:{app_runner.port}"
            logt("log_app_started", lang, url=app_url)
            mark_running(app_runner.port)
            if page_url:
                boot_page.set_running(app_url)
                # 等页面拿到地址并跳转，再收摊；页面没接上就直接打开应用
                if not boot_page.wait_ack(BOOT_ACK_TIMEOUT):
                    app_runner.open_browser()
            else:
                app_runner.open_browser()
        else:
            logt("log_silent_fail", lang, detail=app_runner.error)
            if page_url:
                # 先让页面把失败原因显示出来，再切到引导页
                boot_page.set_error(app_runner.error)
                time.sleep(1.5)
            # 静默模式失败时也要让用户看见：弹引导页
            run_guide()
    finally:
        boot_page.shutdown()


def main() -> int:
    # 启动器自己也要双语：description / help 各写一遍，不引入额外依赖。
    parser = argparse.ArgumentParser(
        description="实验数据可视化工具 · 启动器 / Experimental Data Visualization Tool · Launcher")
    parser.add_argument("--first-run", action="store_true",
                        help="双击脚本进入（首次显示引导） / Entered by double-click (shows the guide)")
    parser.add_argument("--silent", action="store_true",
                        help="桌面快捷方式进入（不引导） / Entered from the desktop shortcut (no guide)")
    args, _unknown = parser.parse_known_args()

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fix_console_encoding()
    current_lang()
    logt("log_launcher", lang, ver="1.0",
         mode=i18n.tr("log_mode_silent" if args.silent else "log_mode_first", lang),
         dir=str(HERE),
         perm=i18n.tr("log_perm_nt" if os.name == "nt" else "log_perm_posix", lang))

    state = read_state()
    if args.silent:
        run_silent()
    else:
        # 已经完成过首次引导 → 不再重复打扰
        if state.get("first_run_done") and deps_ready().get("ok"):
            logt("log_first_done", lang)
            ok = app_runner.start()
            if ok:
                app_runner.open_browser()
                mark_running(app_runner.port)
                return 0
            run_guide()
        else:
            run_guide()
    return 0


if __name__ == "__main__":
    sys.exit(main())
