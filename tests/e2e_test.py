# -*- coding: utf-8 -*-
"""
端到端验证：真的把软件跑起来，验证用户能看到的那一屏。

覆盖需求：
- 三  首次启动引导能起来、API 有数据
- 四  Python 环境检测 → 依赖安装 → 桌面快捷方式（且**只**在首次问）
- 五  启动后浏览器能打开、页面真的响应
- 二  全程不产生 .exe（检查依赖目录）
- 离线：断网也能从 vendor/wheels 装出依赖
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 测试专属端口：不去抢用户自己的 8501
TEST_APP_PORT = 8590

FAIL = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name} {detail}")
        FAIL.append(name)


def http(url: str, timeout: float = 10.0) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read()
    except Exception as exc:
        return 0, str(exc).encode("utf-8", "ignore")


def main() -> int:
    print("\n=== 1. 交付文件齐全性 ===")
    must = ["启动.cmd", "启动静默.vbs", "start.sh", "launcher.py", "requirements.txt",
            "app/main.py", "app/dataio.py", "app/viz.py", "app/theme.py",
            "app/i18n.py", "app/userconf.py",
            "guide/index.html", "guide/boot.html", "scripts/create-shortcut.ps1",
            "README.md", "README.zh-CN.md", "LICENSE", "CONTRIBUTING.md",
            "Dockerfile", "docker-compose.yml", "打包.py"]
    for rel in must:
        check(f"存在 {rel}", (ROOT / rel).is_file())

    print("\n=== 2. .cmd 的括号配对（H2：裸 ) 会提前闭合代码块）===")
    cmd_text = (ROOT / "启动.cmd").read_text(encoding="utf-8")
    depth = 0
    bad = False
    for i, line in enumerate(cmd_text.splitlines(), 1):
        stripped = line.strip()
        if stripped.lower().startswith("rem"):
            continue
        s = line.replace("^(", "").replace("^)", "")
        depth += s.count("(") - s.count(")")
        if depth < 0:
            print(f"    第 {i} 行括号提前闭合：{line}")
            bad = True
            break
    check(".cmd 括号配对且未提前闭合", not bad and depth == 0, f"最终深度 {depth}")

    print("\n=== 3. .ps1 的 BOM 与 PS 5.1 兼容性 ===")
    ps1 = ROOT / "scripts" / "create-shortcut.ps1"
    raw = ps1.read_bytes()
    check("ps1 是 UTF-8 with BOM", raw.startswith(b"\xef\xbb\xbf"),
          "PS 5.1 按 ANSI 读无 BOM 文件 → 中文全乱码")
    check("ps1 只有一个 BOM", not raw[3:].startswith(b"\xef\xbb\xbf"))
    text = raw.decode("utf-8-sig")
    check("没用裸词 UTF8（A10）", "= UTF8" not in text)
    ps_check = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         "$e=$null;[void][System.Management.Automation.Language.Parser]::"
         "ParseFile('" + str(ps1).replace("\\", "\\\\") + "',[ref]$null,[ref]$e);"
         "if($e.Count -gt 0){$e[0].Message;exit 1}else{'PARSE OK'}"],
        capture_output=True, text=True)
    check("ps1 能被真 PowerShell 解析器解析", ps_check.returncode == 0,
          ps_check.stdout + ps_check.stderr)

    print("\n=== 4. 依赖检测与离线安装 ===")
    import launcher
    info = launcher.python_info()
    check("Python 版本 ≥ 3.9", info["ok"], str(info))
    deps = launcher.deps_ready()
    check("依赖已就位（离线安装生效）", deps.get("ok"), str(deps.get("missing")))
    if deps.get("ok"):
        print("       " + json.dumps(deps.get("versions"), ensure_ascii=False))

    pylibs = ROOT / "vendor" / "site-packages"
    if pylibs.is_dir():
        exe_count = len(list(pylibs.rglob("*.exe")))
        check("依赖目录里没有 .exe（需求二）", exe_count == 0, f"发现 {exe_count} 个")
        pyd_count = len(list(pylibs.rglob("*.pyd")))
        print(f"       （.pyd 原生扩展 {pyd_count} 个，非 .exe，不会触发 Defender 打包件规则）")

    print("\n=== 5. 真正启动 App（模拟双击启动）===")
    # 用测试专属端口：不去抢 8501，免得连上用户自己开着的实例。
    runner = launcher.AppRunner(preferred_port=TEST_APP_PORT)
    stale = runner.already_running()
    check("测试端口上没有残留实例", stale is None,
          f"{stale} 端口上还有东西 —— 上一次测试没清理干净，先把它关掉")
    ok = runner.start()
    check("App 启动成功", ok, runner.error)
    # 关键：必须是**自己起的**进程。复用了别人（或者上一轮遗留的僵尸）的实例，
    # 后面那些健康检查全都白测。
    check("确实是自己起的进程（没有复用残留实例）", runner.proc is not None,
          "AppRunner.start() 复用了已存在的实例")
    try:
        if ok:
            port = runner.port
            code, body = http(f"http://127.0.0.1:{port}/_stcore/health")
            check("健康检查通过", code == 200, f"{code} {body[:120]}")
            code, body = http(f"http://127.0.0.1:{port}/")
            check("首页可访问", code == 200, f"{code}")
            check("首页是 Streamlit 应用", b"stApp" in body or b"streamlit" in body.lower(),
                  body[:200].decode("utf-8", "ignore"))

            # 静态资源里应能拿到前端脚本，证明页面真的渲染得起来
            code, _ = http(f"http://127.0.0.1:{port}/_stcore/host-config")
            check("host-config 可访问", code == 200, str(code))

            print("\n=== 6. 桌面快捷方式（需求四）===")
            lnk = launcher.desktop_dir() / "实验数据可视化工具.lnk"
            existed = lnk.exists()
            ok_s, detail = launcher.create_shortcut()
            check("快捷方式创建成功", ok_s, detail)
            if ok_s:
                check("快捷方式文件真的存在", lnk.is_file(), str(lnk))
                # 回读：目标必须是 pythonw.exe（不弹黑窗）+ --silent（不再问）
                ps = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-Command",
                     "$s=New-Object -ComObject WScript.Shell;"
                     "$l=$s.CreateShortcut('" + str(lnk).replace("\\", "\\\\") + "');"
                     "$l.TargetPath+'|'+$l.Arguments"],
                    capture_output=True, text=True)
                out = ps.stdout.strip()
                check("快捷方式指向 pythonw.exe", "pythonw.exe" in out.lower(), out)
                check("快捷方式带 --silent（不再弹提问）", "--silent" in out, out)
                # 清理：不让测试产物留在用户桌面上
                if not existed:
                    try:
                        lnk.unlink()
                        print("       （测试用快捷方式已清理）")
                    except Exception:
                        pass
    finally:
        # 一定要收尾：不 terminate 的话，测试跑完会留一个 Streamlit 僵尸进程，
        # 占着端口和内存；下一轮测试还会连上它，把「没测到」伪装成「测过了」。
        runner.stop()
        time.sleep(0.6)
        check("测试结束后 App 进程已退出（不留僵尸）", runner.proc is None)
        check("测试端口已释放", not launcher.port_alive(TEST_APP_PORT),
              f"{TEST_APP_PORT} 仍被占用")

    print("\n=== 7. 引导页 API（需求三 / 四）+ 本地接口防护 ===")
    from http.server import ThreadingHTTPServer
    import threading
    launcher.GUIDE_TOKEN = "test-token-abc123"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), launcher.GuideHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post_raw(path: str, headers: dict, data: bytes = b"") -> tuple[int, bytes]:
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
                                     data=data, method="POST")
        for k, v in headers.items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except Exception as exc:
            return 0, str(exc).encode("utf-8", "ignore")

    try:
        code, body = http(f"http://127.0.0.1:{port}/")
        check("引导页可访问", code == 200, str(code))
        html = body.decode("utf-8", "ignore")
        check("引导页含中文文案", "实验数据可视化工具" in html)
        check("引导页含英文文案", "Experimental Data Visualization Tool" in html)
        check("引导页有语言切换按钮", 'id="lang-en"' in html and 'id="lang-zh"' in html)
        check("引导页拿到了一次性 token", "test-token-abc123" in html,
              "token 没注入页面，前端写操作会被 403")
        code, body = http(f"http://127.0.0.1:{port}/api/status")
        check("状态接口可用", code == 200, str(code))
        st = json.loads(body.decode("utf-8"))
        check("状态里带 Python 信息", "python" in st and st["python"]["ok"])
        check("状态里带依赖信息", "deps" in st)
        check("状态里标明离线包可用", st.get("offline_wheels") is True,
              "离线 wheel 仓库缺失 → 目标机必须联网")
        check("状态里标明当前版本能否离线安装", isinstance(st.get("offline_supported"), bool),
              "没有这个字段 → 引导页没法区分「包里有」和「本版本能装」")
        check("状态里带预置的离线版本范围", isinstance(st.get("offline_versions"), list),
              str(st.get("offline_versions")))
        check("状态里带日志路径", bool(st.get("log_path")))
        check("状态里带语言标记", st.get("lang") in ("zh", "en"), str(st.get("lang")))

        # --- 本地接口防护（L1）---
        code, body = post_raw("/api/launch", {})
        check("没有 token 的写操作被拒绝", code == 403, f"{code} {body[:80]}")
        code, body = post_raw("/api/launch", {"X-Expviz-Token": "wrong-token"})
        check("错误 token 的写操作被拒绝", code == 403, f"{code} {body[:80]}")
        code, body = post_raw("/api/launch",
                              {"X-Expviz-Token": "test-token-abc123",
                               "Origin": "http://evil.example.com"})
        check("跨站 Origin 的写操作被拒绝", code == 403, f"{code} {body[:80]}")
        # 用 /api/quit 做「放行」用例：它只调 shutdown()，
        # 而测试里全局 guide_server 是 None（真正在跑的那个不是它），所以是空操作。
        # 不能用 /api/launch —— 那会真的再起一个 Streamlit 实例。
        code, body = post_raw("/api/quit",
                              {"X-Expviz-Token": "test-token-abc123",
                               "Origin": f"http://127.0.0.1:{port}"})
        check("本机 Origin + 正确 token 的写操作被放行", code == 200, f"{code} {body[:80]}")
    finally:
        srv.shutdown()
        srv.server_close()
        launcher.GUIDE_TOKEN = ""

    print("\n=== 8. 状态标记（首次 vs 桌面快捷方式）===")
    # 走真实的启动路径标记逻辑：所有启动路径都必须写「首次引导已完成」
    launcher.mark_running(runner.port)
    state = launcher.read_state()
    check("状态文件记录了首次引导完成", state.get("first_run_done") is True, str(state))
    check("状态文件记录了端口", bool(state.get("last_port")), str(state))
    check("再次启动不会重复弹引导（状态可持久化）",
          launcher.read_state().get("first_run_done") is True)

    print("\n" + "=" * 62)
    if FAIL:
        print(f"失败 {len(FAIL)} 项：")
        for f in FAIL:
            print(f"  - {f}")
        return 1
    print("端到端验证全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
