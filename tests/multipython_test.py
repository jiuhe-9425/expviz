# -*- coding: utf-8 -*-
"""
**多 Python 版本**验证：在别的 Python 解释器上真跑一遍「离线安装 → 出图」。

背景（对应外部审查报告的 M4）：
    交付包预置了 3 个版本的依赖锁（3.11 / 3.12 / 3.13）和对应的 wheel。
    之前只在开发机（3.13）上测过，于是「3.11 机器上到底能不能装上」这件事
    一直没人验证过 —— 而 M4 的 bug 恰恰出在这条路上
    （lock_file() 会回退到别的版本的锁，cp311 的 wheel 装到 3.10 上必然失败）。

这个测试做三件事（都在**目标解释器**里跑）：

1. 目标解释器认自己的锁吗？
       lock_file() 必须返回与 sys.version_info 完全一致的那一份；
       版本不在 3.11–3.13 范围内时，必须返回 None（改走在线安装），而不是拿别的版本顶上。

2. 预置的 site-packages（cp313 编译的 .pyd）在目标解释器上**装不上**吗？
       装不上才对 —— 这正是「3.11 机器需要自己装一次依赖」的前提。

3. 用 vendor/wheels + 对应版本的锁做**纯离线**安装，装完能出图吗？
       这一步是重点：pip 会在目标解释器下按自己的 tag 选 wheel，
       装出来的必须是 cp311/cp312 的原生扩展，而不是把 cp313 的塞进去。

用法：
    python tests/multipython_test.py --python "E:\\Anaconda3\\envs\\expviz311\\python.exe"
    python tests/multipython_test.py --python <路径> --expect-lock
    python tests/multipython_test.py --python <路径> --expect-no-lock
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")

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


# ===================================================================== worker
# 在**目标解释器**里跑的那一段
WORKER = r'''
# -*- coding: utf-8 -*-
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import launcher

out = {"python": sys.version.split()[0], "minor": f"{sys.version_info.major}.{sys.version_info.minor}"}

# --- 1. 认不认自己的锁 ---
lock = launcher.lock_file()
out["lock"] = lock.name if lock else None
out["lock_expected"] = f"requirements-py{out['minor']}.txt"

# --- 2. 预置的 site-packages 在本解释器上能不能用 ---
#     cp313 的 .pyd 在 3.11 上本来就该装不上 —— 这正是要装一次依赖的原因。
code = ("import pandas, numpy, matplotlib, streamlit;"
        "print('OK', pandas.__version__, numpy.__version__, matplotlib.__version__, streamlit.__version__)")
r = subprocess.run([sys.executable, "-c", code],
                   env={**os.environ, "PYTHONPATH": str(ROOT / "vendor" / "site-packages")},
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
out["prebaked_ok"] = (r.returncode == 0)
out["prebaked_err"] = (r.stderr or "")[-300:]

# --- 3. 纯离线安装 + 用装出来的依赖出图 ---
if lock:
    tmp = Path(tempfile.mkdtemp(prefix="expviz_mp_"))
    try:
        cmd = [sys.executable, "-m", "pip", "install", "--no-index",
               "--find-links", str(ROOT / "vendor" / "wheels"),
               "-r", str(lock), "--target", str(tmp),
               "--disable-pip-version-check", "--no-warn-script-location"]
        pi = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=1800)
        out["install_rc"] = pi.returncode
        out["install_tail"] = ((pi.stdout or "") + (pi.stderr or ""))[-600:]

        if pi.returncode == 0:
            # 装出来的原生扩展必须是对应版本的 tag
            pyd = sorted(p.name for p in (tmp / "pandas" / "_libs").glob("*.pyd"))
            out["pyd"] = pyd[:4]
            out["pyd_tag_ok"] = all(f"cp{sys.version_info.major}{sys.version_info.minor}" in n
                                    for n in pyd) if pyd else False

            # 只用**装出来的那份**依赖跑一遍完整链路。
            # 下面这段用双引号三连引号包裹（外层的 WORKER 用单引号三连引号），
            # 否则内层再出现单引号三连引号会把外层提前截断。
            app = ROOT / "app"
            probe = r"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import dataio, theme, viz
df = pd.DataFrame({"g": ["A","A","B","B"], "t": [0,1,0,1], "v": [1.0,2,3,4]})
cleaned, rep = dataio.clean_table(df, missing_strategy="keep")
spec = viz.ChartSpec(chart_type="line", x="t", ys=["v"], title="T")
fig, code = viz.render("line", cleaned, spec, theme.apply_style(theme.StyleConfig()))
png = viz.fig_to_bytes(fig, "png")
print(json.dumps({"ok": len(png) > 3000,
                  "pandas": pd.__version__,
                  "numpy": np.__version__,
                  "matplotlib": matplotlib.__version__}))
"""
            rp = subprocess.run([sys.executable, "-c", probe, str(app)],
                                env={**os.environ,
                                     "PYTHONPATH": os.pathsep.join([str(tmp), str(app)]),
                                     "MPLBACKEND": "Agg", "PYTHONIOENCODING": "utf-8"},
                                capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=600)
            out["probe_rc"] = rp.returncode
            out["probe_out"] = (rp.stdout or "").strip()[-400:]
            out["probe_err"] = (rp.stderr or "")[-400:]
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

print("__RESULT__" + json.dumps(out, ensure_ascii=False))
'''


def run_worker(target_python: str) -> dict:
    """在目标解释器里跑 worker，把结果 JSON 拿回来。"""
    with tempfile.TemporaryDirectory(prefix="expviz_mp_worker_") as tmp:
        worker = Path(tmp) / "worker.py"
        worker.write_text(WORKER, encoding="utf-8")
        proc = subprocess.run(
            [target_python, str(worker), str(ROOT)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=3600,
        )
        text = proc.stdout or ""
        marker = "__RESULT__"
        if marker not in text:
            raise RuntimeError(
                f"目标解释器没有跑出结果。\n"
                f"exit={proc.returncode}\n"
                f"stdout={text[-800:]}\nstderr={(proc.stderr or '')[-800:]}")
        blob = text.split(marker, 1)[1].strip().splitlines()[0]
        return json.loads(blob)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="多 Python 版本验证")
    ap.add_argument("--python", required=True, help="目标解释器路径")
    ap.add_argument("--expect-lock", action="store_true",
                    help="断言该版本有精确匹配的锁（3.11/3.12/3.13）")
    ap.add_argument("--expect-no-lock", action="store_true",
                    help="断言该版本**没有**锁，必须改走在线安装")
    args = ap.parse_args()

    target = Path(args.python)
    print(f"\n=== 多 Python 版本验证：{target} ===")
    if not target.is_file():
        check("目标解释器存在", False, str(target))
        return 1

    try:
        res = run_worker(str(target))
    except Exception as exc:
        check("目标解释器跑完 worker", False, f"{type(exc).__name__}: {exc}")
        return 1

    minor = res["minor"]
    print(f"       目标 Python {res['python']}（{minor}）")

    # --- 1. 锁文件 ---
    if args.expect_no_lock:
        check(f"Python {minor}：没有精确匹配的锁（必须改走在线安装）",
              res["lock"] is None,
              f"却拿到了 {res['lock']} —— 那个 wheel 的 cp 标签对不上，必然装失败")
        print(f"       （说明：预置依赖只覆盖 3.11–3.13；{minor} 走开放版本 + 在线镜像）")
    else:
        check(f"Python {minor}：认自己的锁",
              res["lock"] == res["lock_expected"],
              f"拿到 {res['lock']}，期望 {res['lock_expected']}")
        check(f"Python {minor}：预置的 site-packages 装不上（所以需要装一次）",
              res["prebaked_ok"] is False,
              "预置依赖竟然能直接用？那 wheel 标签和版本对不上，得查")

        # --- 3. 离线安装 + 出图 ---
        check(f"Python {minor}：离线安装成功",
              res.get("install_rc") == 0,
              (res.get("install_tail") or "")[-400:])
        if res.get("install_rc") == 0:
            check(f"Python {minor}：装出来的原生扩展是 cp 版本匹配的",
                  res.get("pyd_tag_ok") is True,
                  str(res.get("pyd")))
            check(f"Python {minor}：用装出来的依赖能读数据→清洗→出图",
                  res.get("probe_rc") == 0 and '"ok": true' in (res.get("probe_out") or "").lower(),
                  (res.get("probe_err") or res.get("probe_out") or "")[-400:])
            print(f"       （装出来的版本：{res.get('probe_out', '')[:160]}）")

    print("\n" + "=" * 60)
    if FAILS:
        print(f"失败 {len(FAILS)} 项（通过 {PASSES} 项）：")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print(f"多 Python 版本验证通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
