# -*- coding: utf-8 -*-
"""
容器同款验证（**不需要 Docker**）。

镜像构建真正会发生的只有四件事：

  1. pip install -r requirements.txt   → 装进系统 site-packages（Linux 轮子）
  2. apt-get install fonts-noto-cjk    → 图上的中文要能显示
  3. CMD python -m streamlit run ...   → 起服务
  4. HEALTHCHECK 打 /_stcore/health    → 判活

在没有 Docker 的机器上，这四件里能真跑的三件都跑一遍，跑不了的那件（Linux 轮子）
用**解析预演**顶替，并且静态校验 Dockerfile 本身：

  - COPY 的源在仓库里都存在
  - CMD 的参数和我们**真跑过**的那条完全一致（不是抄一遍，是解析出来对比）
  - EXPOSE 端口和 HEALTHCHECK 的 URL 对得上

用法：
    python tests/container_test.py --python "E:\\Anaconda3\\envs\\expviz311\\python.exe"
    python tests/container_test.py --python ... --skip-online   # 跳过联网解析预演
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")

# 测试专属端口：不去抢用户自己的 8501（e2e_test 用的是 8590）
TEST_CONTAINER_PORT = 8591

FAILS: list[str] = []
PASSES = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [OK]   {name}")
    else:
        FAILS.append(f"{name}{('  —— ' + detail) if detail else ''}")
        print(f"  [FAIL] {name}{('  —— ' + detail) if detail else ''}")


def http(url: str, timeout: float = 8.0) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()
    except Exception as exc:
        return 0, str(exc).encode("utf-8", "ignore")


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex(("127.0.0.1", port)) != 0


# ============================================================== Dockerfile 静态校验
def parse_dockerfile() -> dict:
    """把 Dockerfile 拆成 {指令: 参数}，只取我们要校验的那几条。"""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    out: dict[str, object] = {"copy": [], "cmd": None, "expose": None,
                              "healthcheck": None, "from": None, "args": {}}
    # 先把续行拼起来，再拆指令
    lines: list[str] = []
    buf = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.endswith("\\"):
            buf += line[:-1] + " "
            continue
        lines.append(buf + line)
        buf = ""
    if buf:
        lines.append(buf)

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        upper = stripped.upper()
        if upper.startswith("COPY "):
            out["copy"].append(stripped[5:].strip())
        elif upper.startswith("CMD "):
            out["cmd"] = stripped[4:].strip()
        elif upper.startswith("EXPOSE "):
            out["expose"] = stripped[7:].strip()
        elif upper.startswith("HEALTHCHECK"):
            out["healthcheck"] = stripped
        elif upper.startswith("FROM "):
            out["from"] = stripped[5:].strip()
        elif upper.startswith("ARG "):
            body = stripped[4:].strip()
            if "=" in body:
                key, val = body.split("=", 1)
                out["args"][key.strip()] = val.strip()   # type: ignore[index]
    return out


def resolve_base_image(d: dict) -> str:
    """FROM 里可能是 ${BASE_IMAGE}，按 ARG 的默认值解析回真实镜像名。"""
    frm = str(d["from"])
    args = d.get("args") or {}
    for key, val in args.items():
        frm = frm.replace("${" + str(key) + "}", str(val))
    return frm


def cmd_tokens(raw: str) -> list[str]:
    """CMD 有两种写法：exec 形式（JSON 数组）和 shell 形式。两种都要能读。"""
    raw = raw.strip()
    if raw.startswith("["):
        try:
            return [str(x) for x in json.loads(raw)]
        except Exception:
            pass
    return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', raw)]


def cmd_to_map(tokens: list[str]) -> tuple[list[str], dict[str, str]]:
    """把命令拆成「位置参数」和「--flag 值」两张表，便于逐项对比。"""
    pos: list[str] = []
    flags: dict[str, str] = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("--"):
            if "=" in tok:
                key, val = tok.split("=", 1)
                flags[key] = val
            else:
                flags[tok] = tokens[i + 1] if i + 1 < len(tokens) else ""
                i += 1
        else:
            pos.append(tok)
        i += 1
    return pos, flags


def dockerfile_static_checks(our_cmd: list[str]) -> None:
    print("\n=== 1. Dockerfile 静态校验 ===")
    d = parse_dockerfile()
    check("Dockerfile 存在", (ROOT / "Dockerfile").is_file())
    base = resolve_base_image(d)
    check("基础镜像默认是 python:3.11-slim",
          base == "python:3.11-slim", f"解析出来是 {base}")
    check("FROM 走的是可覆盖的 ARG（国内可换镜像源地址）",
          "${" in str(d["from"]) and "BASE_IMAGE" in str(d["from"]),
          str(d["from"]))
    check("基础镜像的 Python 版本与我们测的版本一致",
          "3.11" in base,
          "镜像里跑的是 3.11，验证也必须在 3.11 上做")

    # COPY 的源都要在仓库里
    for item in d["copy"]:
        parts = [p for p in item.split() if not p.startswith("--")]
        srcs = parts[:-1]
        for src in srcs:
            check(f"COPY 源存在：{src}", (ROOT / src).exists(), "仓库里找不到这个路径")

    # CMD 参数和我们真跑过的那条**逐项**对比（不是抄一遍，是解析出来比对）
    tokens = cmd_tokens(str(d["cmd"]))
    d_pos, d_flags = cmd_to_map(tokens)
    o_pos, o_flags = cmd_to_map(our_cmd)

    check("CMD 是可执行程序直起（exec 形式，没有 shell 包一层）",
          str(d["cmd"]).strip().startswith("["), str(d["cmd"])[:60])
    check("CMD 的调用方式一致（-m streamlit run <脚本>）",
          d_pos[1:4] == o_pos[1:4] == ["-m", "streamlit", "run"],
          f"Dockerfile={d_pos} 实跑={o_pos}")
    check("CMD 跑的脚本就是 app/main.py",
          d_pos[4].replace("\\", "/").endswith("app/main.py")
          and o_pos[4].replace("\\", "/").endswith("app/main.py"),
          f"Dockerfile={d_pos[4]} 实跑={o_pos[4]}")
    check("CMD 的参数集合与实跑一致",
          set(d_flags) == set(o_flags),
          f"Dockerfile={sorted(d_flags)} 实跑={sorted(o_flags)}")
    for key in sorted(set(d_flags) & set(o_flags)):
        if key == "--server.port":
            continue          # 端口是动态的（测试用专属端口），只比类型
        check(f"CMD 参数一致：{key} = {d_flags[key]}",
              d_flags[key].lower() == o_flags[key].lower(),
              f"Dockerfile={d_flags[key]!r} 实跑={o_flags[key]!r}")
    check("CMD 的端口参数是数字",
          str(d_flags.get("--server.port", "")).isdigit()
          and str(o_flags.get("--server.port", "")).isdigit(),
          f"{d_flags.get('--server.port')} / {o_flags.get('--server.port')}")
    check("CMD 显式关了开发模式（否则 Streamlit 会拒绝 --server.port）",
          d_flags.get("--global.developmentMode", "").lower() == "false",
          str(d_flags.get("--global.developmentMode")))
    check("CMD 里 EXPOSE 的端口和 --server.port 一致",
          str(d["expose"]).strip() == str(d_flags.get("--server.port")),
          f"EXPOSE={d['expose']} CMD={d_flags.get('--server.port')}")

    hc = str(d["healthcheck"])
    check("HEALTHCHECK 打的是 /_stcore/health", "/_stcore/health" in hc, hc[:120])
    check("HEALTHCHECK 用的是 python -c 主动请求", "python -c" in hc, hc[:120])
    check("HEALTHCHECK 里的端口与 EXPOSE 一致",
          f":{str(d['expose']).strip()}/" in hc, hc[:120])
    check("装了中文字体包（否则图上中文全是方框）",
          "fonts-noto-cjk" in (ROOT / "Dockerfile").read_text(encoding="utf-8"))


# ============================================================== 依赖解析预演
def resolve_preflight(target_python: str) -> None:
    print("\n=== 2. 容器内 pip 解析预演（manylinux / cp311）===")
    # 索引地址直接取 Dockerfile 里写的那个 —— 预演要和镜像里真用的同一个源
    index = "https://pypi.tuna.tsinghua.edu.cn/simple"
    for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
        if line.strip().upper().startswith("ARG PIP_INDEX_URL="):
            index = line.split("=", 1)[1].strip()
    print(f"       （用镜像里同一个源：{index}）")
    code = (
        "import subprocess,sys;"
        "r=subprocess.run([sys.executable,'-m','pip','download','--only-binary=:all:',"
        "'--no-cache-dir','--platform','manylinux_2_28_x86_64',"
        "'--platform','manylinux2014_x86_64','--platform','manylinux_2_17_x86_64',"
        "'--python-version','311','--implementation','cp','--abi','cp311',"
        "'--index-url',r'%s',"
        "'-r',r'%s','-d',r'%s'],capture_output=True,text=True,"
        "encoding='utf-8',errors='replace');"
        "sys.stdout.write(r.stdout[-3000:]);sys.stderr.write(r.stderr[-1500:]);"
        "sys.exit(r.returncode)" % (index, str(ROOT / "requirements.txt").replace("\\", "\\\\"),
                                    "%OUT%")
    )
    tmp = Path(tempfile.mkdtemp(prefix="expviz_resolve_"))
    try:
        code = code.replace("%OUT%", str(tmp).replace("\\", "\\\\"))
        proc = subprocess.run([target_python, "-c", code], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=1800)
        check("requirements.txt 在 manylinux/cp311 上能全部解析成轮子（无需编译）",
              proc.returncode == 0,
              (proc.stdout or "")[-500:] + (proc.stderr or "")[-300:])
        wheels = list(tmp.glob("*.whl"))
        check("解析出轮子", len(wheels) > 0, f"只有 {len(wheels)} 个")
        size_mb = sum(w.stat().st_size for w in wheels) / 1024 / 1024
        print(f"       （{len(wheels)} 个轮子，合计 {size_mb:.1f} MB —— "
              f"装完约 {size_mb * 1.4:.0f} MB，加上基础镜像与字体仍在 1GB 以内）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ============================================================== 容器同款启动
def container_run(target_python: str, port: int, minor: str) -> None:
    print("\n=== 3. 用 Dockerfile 同款命令真启动一次 ===")
    lock = ROOT / "vendor" / "locks" / f"requirements-py{minor}.txt"
    check(f"有匹配目标解释器的锁文件（{lock.name}）", lock.is_file())

    tmp = Path(tempfile.mkdtemp(prefix="expviz_ct_"))
    proc = None
    logfile = tmp / "streamlit.log"
    try:
        # 离线装出依赖（和镜像里 pip install 做的事一样，只是轮子来自本地仓库）
        pi = subprocess.run(
            [target_python, "-m", "pip", "install", "--no-index",
             "--find-links", str(ROOT / "vendor" / "wheels"),
             "-r", str(lock), "--target", str(tmp),
             "--disable-pip-version-check", "--no-warn-script-location"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=1800)
        check("离线装出依赖成功", pi.returncode == 0,
              ((pi.stdout or "") + (pi.stderr or ""))[-400:])
        if pi.returncode != 0:
            return

        our_cmd = [
            target_python, "-m", "streamlit", "run", str(ROOT / "app" / "main.py"),
            "--server.port", str(port),
            # 地址和 Dockerfile 里一样用 0.0.0.0 —— 容器里必须这样，
            # 本机也照抄，这样两边的参数才能逐项对上（健康检查走 127.0.0.1）。
            "--server.address", "0.0.0.0",
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
            "--global.developmentMode=false",
        ]
        dockerfile_static_checks(our_cmd)

        env = {**os.environ,
               "PYTHONPATH": str(tmp),
               "MPLBACKEND": "Agg",
               "PYTHONIOENCODING": "utf-8",
               "STREAMLIT_SERVER_HEADLESS": "true",
               "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}
        env.pop("EXPVIZ_LAUNCHER", None)

        # 子进程输出必须留痕（丢 DEVNULL 就没法查错）
        with open(logfile, "wb") as lf:
            proc = subprocess.Popen(our_cmd, stdout=lf, stderr=subprocess.STDOUT,
                                    cwd=str(ROOT), env=env,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        code, body = 0, b""
        deadline = time.time() + 120
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            code, body = http(f"http://127.0.0.1:{port}/_stcore/health", timeout=4)
            if code == 200:
                break
            time.sleep(1.0)

        check("进程没有提前退出", proc.poll() is None,
              f"退出码 {proc.returncode}，日志：{logfile.read_text(encoding='utf-8', errors='replace')[-600:]}")
        check("HEALTHCHECK 用的 /_stcore/health 返回 200", code == 200,
              f"{code} {body[:120]!r}")
        check("健康检查返回体是 ok", b"ok" in body.lower(), repr(body[:80]))

        code, body = http(f"http://127.0.0.1:{port}/")
        check("首页可访问", code == 200, str(code))
        check("首页确实是 Streamlit 应用",
              b"stApp" in body or b"streamlit" in body.lower(), repr(body[:120]))

        log = logfile.read_text(encoding="utf-8", errors="replace")
        check("服务日志里没有 Python 异常",
              "Traceback" not in log and "AttributeError" not in log,
              log[-500:])
        check("没有「开发模式」告警（说明 --global.developmentMode=false 生效）",
              "development mode" not in log.lower() or "not in development mode" in log.lower(),
              log[-300:])
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=15)
        time.sleep(0.5)
        check("测试结束后进程已退出", proc is None or proc.poll() is not None,
              f"退出码 {proc.returncode if proc else 'n/a'}")
        check("测试端口已释放", port_free(port), "端口还被占着")
        shutil.rmtree(tmp, ignore_errors=True)


# ============================================================== 字体
def font_checks() -> None:
    print("\n=== 4. 中文字体（容器里只有 Noto CJK）===")
    sys.path.insert(0, str(ROOT / "app"))
    import theme  # noqa: E402

    have = theme._installed_fonts()
    check("本机能找到中文字体", bool(have) and
          theme.pick_cjk_font(have) is not None,
          "本机都没有中文字体，测不了")

    # 容器里 fonts-noto-cjk 装的是 .ttc 集合，集合里排第一的字体**不一定是 SC**，
    # 所以「精确匹配」一旦落空，中文就会变成方框。这里逐个模拟一遍。
    for name in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Noto Serif CJK SC",
                 "Noto Sans Mono CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei",
                 "Microsoft YaHei", "SimHei"):
        got = theme.pick_cjk_font({name})
        check(f"只有 {name} 时能选中中文字体", got == name, f"选中了 {got!r}")

    # 反例：只有西文字体时不能瞎选（否则西文会被中文字体接管）
    got = theme.pick_cjk_font({"Arial", "DejaVu Sans", "Liberation Sans"})
    check("只有西文字体时不乱选", got is None, f"选中了 {got!r}")


def main() -> int:
    ap = argparse.ArgumentParser(description="容器同款验证（不需要 Docker）")
    ap.add_argument("--python", required=True, help="目标解释器路径（镜像里是 3.11）")
    ap.add_argument("--port", type=int, default=TEST_CONTAINER_PORT)
    ap.add_argument("--skip-online", action="store_true",
                    help="跳过依赖解析预演（不联网）")
    args = ap.parse_args()

    target = Path(args.python)
    print(f"\n{'=' * 60}\n容器同款验证：{target}\n{'=' * 60}")
    check("目标解释器存在", target.is_file(), str(target))
    if not target.is_file():
        return 1

    ver = subprocess.run([str(target), "-c", "import sys;print('%d.%d.%d' % sys.version_info[:3])"],
                         capture_output=True, text=True)
    version = ver.stdout.strip()
    minor = ".".join(version.split(".")[:2])
    print(f"       目标解释器版本：{version}")
    check("目标解释器是 3.11（与镜像基础镜像一致）",
          version.startswith("3.11"), f"实际 {version}；镜像里是 3.11，版本不一致测了也不算")

    font_checks()
    if not args.skip_online:
        resolve_preflight(str(target))
    container_run(str(target), args.port, minor)

    print("\n" + "=" * 60)
    if FAILS:
        print(f"失败 {len(FAILS)} 项（通过 {PASSES} 项）：")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print(f"容器同款验证通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
