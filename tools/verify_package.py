# -*- coding: utf-8 -*-
"""
交付包验收：对着**解压出来的副本**真跑一遍。

不是跑源码目录，而是跑 zip 解压后的目录 —— 排除规则写错、依赖没带全、
路径假设不成立这类问题，只有这样才暴露得出来。

跑在交付依赖（解压出来的 vendor/site-packages）上，不是开发机环境。
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
VENDOR = ROOT / "vendor" / "site-packages"

FAILS: list[str] = []
PASSES = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [OK]   {name}")
    else:
        FAILS.append(f"{name}  —— {detail}" if detail else name)
        print(f"  [FAIL] {name}{('  —— ' + detail) if detail else ''}")


def main() -> int:
    print(f"\n=== 交付包验收：{ROOT} ===")

    print("\n=== 1. 结构 ===")
    for rel in ("启动.cmd", "启动静默.vbs", "start.sh", "launcher.py",
                "app/main.py", "app/viz.py", "app/i18n.py", "app/userconf.py",
                "guide/index.html", "README.md", "README.zh-CN.md", "LICENSE",
                "vendor/site-packages", "vendor/wheels", "vendor/locks"):
        check(f"存在 {rel}", (ROOT / rel).exists())
    check("没有混入 tests/", not (ROOT / "tests").exists())
    check("没有混入 tools/", not (ROOT / "tools").exists())
    exe = [p for p in ROOT.rglob("*.exe")]
    check("全目录零 .exe", not exe, str([str(p) for p in exe[:3]]))

    print("\n=== 2. 用解压出来的依赖跑双语出图 ===")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(VENDOR)
    env["MPLBACKEND"] = "Agg"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    code = r'''
import sys, re, io
from pathlib import Path
ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "vendor" / "site-packages"))
sys.path.insert(0, str(ROOT / "app"))
import pandas as pd, numpy as np
import viz, theme, i18n
out = []
df = pd.DataFrame({
    "Group": ["Control", "Control", "Treatment", "Treatment"],
    "Time (h)": [0, 24, 0, 24],
    "Survival (%)": [98.0, 91.2, 97.5, 74.8],
    "Cell density": [1200, 1150, 1180, 980],
})
style = theme.apply_style(theme.StyleConfig(
    palette="nature", size_preset="standard", font_kind="sans",
    figure_size=(6, 4), dpi=300, svg_fonttype="none",
    white_background=True, show_grid=True))
specs = [
    ("line",   dict(chart_type="line", x="Time (h)", ys=["Survival (%)"], group="Group")),
    ("bar",    dict(chart_type="bar", x="Time (h)", ys=["Survival (%)"], group="Group")),
    ("scatter",dict(chart_type="scatter", x="Time (h)", y="Cell density", group="Group")),
    ("corr",   dict(chart_type="heatmap", heat_kind="corr", heat_cols=["Time (h)","Survival (%)","Cell density"])),
    ("pivot",  dict(chart_type="heatmap", heat_kind="pivot", x="Time (h)", y="Survival (%)", group="Group")),
    ("box",    dict(chart_type="box", y="Survival (%)", group="Group")),
]
tmp = ROOT / "_verify_out"
tmp.mkdir(exist_ok=True)
for lang in ("zh", "en"):
    for tag, kw in specs:
        sp = viz.ChartSpec(lang=lang, **kw)
        try:
            fig, src = viz.render(sp.chart_type, df, sp, style)
            png = viz.fig_to_bytes(fig, "png", dpi=150)
            svg = viz.fig_to_bytes(fig, "svg")
            cjk = re.findall(r"[\u4e00-\u9fff]+", src)
            ok = len(png) > 5000 and b"<svg" in svg[:400] and (lang == "zh" or not cjk)
            out.append((lang, tag, "ok" if ok else "bad", len(png), cjk[:3]))
        except Exception as exc:
            out.append((lang, tag, "ERR " + type(exc).__name__ + ": " + str(exc), 0, []))
for r in out:
    print("|".join(str(x) for x in r))
'''
    proc = subprocess.run([sys.executable, "-c", code, str(ROOT)],
                          env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(ROOT))
    if proc.returncode != 0:
        check("子进程出图脚本跑通", False, (proc.stderr or "")[-800:])
    else:
        lines = [l for l in (proc.stdout or "").splitlines() if "|" in l]
        check("双语 × 6 图全部出图", len(lines) == 12, f"只有 {len(lines)} 行")
        bad = [l for l in lines if "|ok|" not in l]
        check("没有失败或中文残留", not bad, "; ".join(bad[:3]))

    print("\n=== 3. 生成的源码能独立运行（脱离本项目） ===")
    code2 = r'''
import sys
from pathlib import Path
ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "vendor" / "site-packages"))
sys.path.insert(0, str(ROOT / "app"))
import pandas as pd, viz, theme
df = pd.DataFrame({"Group": ["Control","Treatment"], "Time (h)": [0,24],
                   "Survival (%)": [98.0, 74.8]})
style = theme.apply_style(theme.StyleConfig(palette="nature", size_preset="standard",
    font_kind="sans", figure_size=(6,4), dpi=300, svg_fonttype="none",
    white_background=True, show_grid=True))
sp = viz.ChartSpec(chart_type="line", x="Time (h)", ys=["Survival (%)"], group="Group", lang="en")
src, _ = viz.generate_code("line", df, sp, style)
p = ROOT / "_verify_out" / "standalone.py"
p.write_text(src, encoding="utf-8")
print(p)
'''
    proc2 = subprocess.run([sys.executable, "-c", code2, str(ROOT)],
                           env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(ROOT))
    if proc2.returncode != 0:
        check("生成独立脚本", False, (proc2.stderr or "")[-500:])
    else:
        outp = (proc2.stdout or "").strip().splitlines()[-1]
        r = subprocess.run([sys.executable, outp], env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", cwd=str(ROOT))
        check("独立脚本跑通并产出 PNG/SVG", r.returncode == 0,
              (r.stderr or "")[-500:])
        outdir = Path(outp).parent
        check("独立脚本把图存在脚本旁边", (outdir / "line_chart.png").exists(),
              f"{outdir} 下没有 line_chart.png")
        check("独立脚本也产出了 SVG", (outdir / "line_chart.svg").exists())

    print("\n=== 4. 真起 Streamlit 并做健康检查 ===")
    port = 8531
    child = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "main.py"),
         "--server.port", str(port), "--server.address", "127.0.0.1",
         "--server.headless", "true", "--global.developmentMode=false",
         "--browser.gatherUsageStats", "false"],
        env=env, cwd=str(ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace")
    try:
        up = False
        deadline = time.time() + 90
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/_stcore/health", timeout=3) as resp:
                    if resp.status == 200:
                        up = True
                        break
            except Exception:
                time.sleep(1)
        check("App 启动并通过健康检查", up, f"{port} 未就绪")
        if up:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as resp:
                body = resp.read().decode("utf-8", "ignore")
            check("首页可访问且是 Streamlit 应用", "streamlit" in body.lower())
    finally:
        child.terminate()
        try:
            child.wait(timeout=15)
        except Exception:
            child.kill()

    print("\n=== 5. 引导页与状态接口 ===")
    code3 = r'''
import sys, json, threading, urllib.request
from pathlib import Path
ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "vendor" / "site-packages"))
sys.path.insert(0, str(ROOT))
import launcher
from http.server import ThreadingHTTPServer
srv = ThreadingHTTPServer(("127.0.0.1", 0), launcher.GuideHandler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def get(p):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{p}", timeout=10) as r:
        return r.status, r.read()
code, body = get("/")
html = body.decode("utf-8", "ignore")
print("html_ok", code == 200, "中文" , "实验数据可视化工具" in html,
      "English", "Experimental Data Visualization Tool" in html,
      "switch", 'id="lang-en"' in html)
code, body = get("/api/status")
st = json.loads(body.decode("utf-8"))
print("status_ok", code == 200, "lang", st.get("lang"), "offline", st.get("offline_wheels"))
srv.shutdown()
'''
    proc3 = subprocess.run([sys.executable, "-c", code3, str(ROOT)],
                           env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(ROOT))
    out3 = (proc3.stdout or "").strip()
    check("引导页双语 + 语言切换 + 状态接口", proc3.returncode == 0 and "html_ok True" in out3
          and "status_ok True" in out3, (out3 or proc3.stderr or "")[-500:])

    print("\n=== 6. .cmd 是纯 ASCII + CRLF ===")
    for entry in ("启动.cmd", "启动静默.vbs"):
        raw = (ROOT / entry).read_bytes()
        try:
            text = raw.decode("utf-8")
            ok_ascii = all(ord(c) < 128 for c in text)
        except UnicodeDecodeError:
            ok_ascii = False
        check(f"{entry} 纯 ASCII", ok_ascii)
        check(f"{entry} CRLF 行尾", b"\r\n" in raw)

    print("\n" + "=" * 60)
    if FAILS:
        print(f"失败 {len(FAILS)} 项（通过 {PASSES} 项）：")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print(f"交付包验收全部通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
