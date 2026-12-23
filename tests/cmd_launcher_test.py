# -*- coding: utf-8 -*-
"""
真的执行 启动.cmd 的测试。

背景（实测踩过）：
    早期版本把 `py -3` 整体塞进 PYEXE，调用时写成 "%PYEXE%" launcher.py，
    cmd 就把 "py -3" 当成整个文件名去找 —— 报
        '"py -3"' is not recognized as an internal or external command
    而 python.org 官方安装包**一定**会装 py.exe，
    所以凡是照着引导页装完 Python 的新用户，双击启动必挂。

    这个 bug 在本机一直测不出来，因为开发机装的是 Anaconda，没有 py 启动器，
    .cmd 总是走 python 那条分支。

所以这个测试做两遍：
    A. 本机没有 py  → 走 python 分支
    B. 临时做一个假的 py.exe 放进 PATH → 走 py 分支（就是出事的那条）
两边都必须把 launcher.py 真正跑起来，并拿到 --first-run 参数。

关于 B 里的假 py 为什么必须编译成 .exe 而不是 .cmd：
    真实 py.exe 是原生可执行文件。cmd.exe 里「批处理调用批处理」有自己
    的一套嵌套语义 —— 假 .cmd 要么不把控制流还给调用方，要么直接把
    调用方一起带跑完，两种行为真实 py.exe 都不会有。所以 .cmd 假货测的是
    一个现场根本不存在的情况。
    这里用 csc.exe（.NET Framework 自带）现场编译一个 .exe 假 py，
    行为与真实 py.exe 对齐。
    它只是测试夹具：tests/ 被 .packageignore 排除，不进交付包。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")

FAILS: list[str] = []
PASSES = 0
SKIPS: list[str] = []

# csc.exe 的候选位置（.NET Framework 自带的 C# 编译器）
CSC_CANDIDATES = [
    r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe",
]

STUB = '''# -*- coding: utf-8 -*-
import sys
print("LAUNCHER_ARGV=" + " ".join(sys.argv[1:]))
sys.exit(0)
'''


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [OK]   {name}")
    else:
        FAILS.append(f"{name}{('  —— ' + detail) if detail else ''}")
        print(f"  [FAIL] {name}{('  —— ' + detail) if detail else ''}")


def skip(name: str, reason: str) -> None:
    SKIPS.append(f"{name}（{reason}）")
    print(f"  [SKIP] {name} —— {reason}")


def find_csc() -> str | None:
    for c in CSC_CANDIDATES:
        if os.path.isfile(c):
            return c
    return None


def build_fake_py(dest_dir: Path) -> str | None:
    """把 tests/fixtures/fake_py.cs 编译成 dest_dir/py.exe。"""
    csc = find_csc()
    if csc is None:
        return None
    src = ROOT / "tests" / "fixtures" / "fake_py.cs"
    if not src.is_file():
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    exe = dest_dir / "py.exe"
    proc = subprocess.run(
        [csc, "/nologo", f"/out:{exe}", str(src)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    if proc.returncode != 0 or not exe.is_file():
        return None
    return str(exe)


def run_cmd_case(label: str, with_fake_py: bool) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="expviz_cmd_"))
    try:
        # 只把入口脚本和假的 launcher 放进去，模拟「用户双击启动.cmd」
        shutil.copy2(ROOT / "启动.cmd", tmp / "启动.cmd")
        (tmp / "launcher.py").write_text(STUB, encoding="utf-8")
        (tmp / "guide").mkdir(exist_ok=True)
        (tmp / "guide" / "index.html").write_text("<html></html>", encoding="utf-8")

        env = os.environ.copy()
        logfile = tmp / "py_calls.log"
        if with_fake_py:
            bindir = tmp / "fakebin"
            exe = build_fake_py(bindir)
            if exe is None:
                skip(f"{label}：launcher 真的被调用了",
                     "找不到 csc.exe，无法编译假 py.exe")
                return
            env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
            env["EXPVIZ_TEST_PYTHON"] = sys.executable
            env["EXPVIZ_TEST_PY_LOG"] = str(logfile)

        # `< nul` 是必须的：万一失败，.cmd 里的 pause 会等输入
        proc = subprocess.run(
            ["cmd", "/c", "启动.cmd"],
            cwd=str(tmp), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180,
            stdin=subprocess.DEVNULL,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        check(f"{label}：launcher 真的被调用了",
              "LAUNCHER_ARGV=--first-run" in out,
              f"退出码 {proc.returncode}，输出：{out.strip()[:300]}")
        check(f"{label}：没有出现引号错误",
              "not recognized" not in out,
              out.strip()[:300])

        if with_fake_py:
            # 假 py.exe 记录了 启动.cmd 实际传进来的参数向量：
            # 必须包含 launcher.py 的完整路径和 --first-run，
            # 而且 "-3" 已经被吃掉（不能漏进脚本名里）。
            raw = logfile.read_text(encoding="utf-8") if logfile.is_file() else ""
            blocks = [b for b in raw.split("---INVOCATION---") if b.strip()]
            check(f"{label}：py 被调用了两次（探测 + 启动）",
                  len(blocks) == 2, f"实际 {len(blocks)} 次，日志：{raw[:300]}")
            last = blocks[-1] if blocks else ""
            lines = [x for x in last.strip().splitlines() if x]
            check(f"{label}：传给 py 的是 launcher.py 而不是 'py -3'",
                  bool(lines) and lines[0].lower().endswith("launcher.py"),
                  f"实参：{lines}")
            check(f"{label}：--first-run 完整传到了",
                  "--first-run" in lines, f"实参：{lines}")
            check(f"{label}：-3 没有混进脚本名",
                  not any(x.strip() == "-3" for x in lines), f"实参：{lines}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    print("\n=== 1. 启动.cmd 的 Python 探测（真实执行）===")
    run_cmd_case("无 py 启动器", with_fake_py=False)
    run_cmd_case("有 py 启动器", with_fake_py=True)

    print("\n=== 2. 启动.cmd 的静态约束 ===")
    raw = (ROOT / "启动.cmd").read_bytes()
    text = raw.decode("utf-8")
    check("纯 ASCII（中文会让 cmd.exe 读错行边界）",
          all(ord(c) < 128 for c in text))
    check("CRLF 行尾", b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n"))
    check("程序名与参数分开（PYEXE / PYARGS）",
          "set \"PYEXE=py\"" in text and "set \"PYARGS=-3\"" in text)
    check("没有把带参数的命令整体加引号",
          'set "PYEXE=py -3"' not in text)
    check("调用时用 %PYARGS% 而不是把参数塞进变量",
          '"%PYEXE%" %PYARGS% "%HERE%launcher.py"' in text)

    print("\n" + "=" * 60)
    if SKIPS:
        for s in SKIPS:
            print(f"  跳过：{s}")
    if FAILS:
        print(f"失败 {len(FAILS)} 项（通过 {PASSES} 项）：")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print(f"启动脚本验证全部通过（通过 {PASSES} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
