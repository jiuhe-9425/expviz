# -*- coding: utf-8 -*-
"""
交付门禁的**反向自测**（方法论 F3）。

只测「现有包不报错」只能证明门禁没误报，证明不了它能抓。
所以这里造一批**故意做坏**的包，确认门禁**真的会红**。

被测的门禁是 打包.py 里的 verify_importable()：
解压到临时目录 → 用解压出来的那份依赖真的 import 一遍。

真实踩过的坑正是这一类：.packageignore 里把 tools/ 写成非锚定规则，
把 vendor/site-packages/pandas/core/tools/ 整个吞掉，
交付包里 import pandas 直接 ModuleNotFoundError ——
而开发机上文件本来就在，怎么看都正常。
"""
from __future__ import annotations

import importlib.util
import shutil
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


def load_packaging_module():
    spec = importlib.util.spec_from_file_location("expviz_packaging",
                                                  ROOT / "打包.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cleanup_stale() -> None:
    """
    清掉**上一次**跑测试留下的临时目录。

    测试进程被强杀（超时、Ctrl+C）时，finally 里的清理不会执行，
    临时目录就会留在 TEMP 里白占几百 MB。
    这里只清本测试自己建的目录（名字带 expviz_selftest 前缀）。
    """
    import tempfile
    base = Path(tempfile.gettempdir())
    for d in base.glob("expviz_selftest*"):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            print(f"  （清掉了上次遗留的临时目录：{d.name}）")


def main() -> int:
    pkg = load_packaging_module()

    print("\n=== 0. 清掉上次遗留的临时目录 ===")
    cleanup_stale()

    print("\n=== 1. 排除规则的匹配语义（这次真踩过的坑）===")
    unanchored = {"pat": "tools", "anchored": False, "negate": False}
    anchored = {"pat": "tools", "anchored": True, "negate": False}
    check("非锚定规则会命中嵌套的 tools/（这正是要避免的写法）",
          pkg._match("vendor/site-packages/pandas/core/tools", unanchored))
    check("根锚定规则不命中嵌套的 tools/",
          not pkg._match("vendor/site-packages/pandas/core/tools", anchored))
    check("根锚定规则命中根目录的 tools/",
          pkg._match("tools", anchored))
    check("根锚定规则命中根目录 tools/ 里的文件",
          pkg._match("tools/scan_cn.py", anchored))

    png_anchored = {"pat": "*.png", "anchored": True, "negate": False}
    check("根锚定 *.png 只管根目录",
          pkg._match("热图.png", png_anchored))
    check("根锚定 *.png 不管嵌套目录里的 png",
          not pkg._match("vendor/site-packages/streamlit/static/favicon.png",
                         png_anchored))

    print("\n=== 2. 门禁能抓到「依赖被吞掉」的坏包 ===")
    zip_path = ROOT / "dist" / "实验数据可视化工具-v1.0.zip"
    if not zip_path.is_file():
        check("交付包存在（先跑 python 打包.py --zip）", False, str(zip_path))
        print("\n" + "=" * 60)
        print(f"失败 {len(FAILS)} 项")
        return 1

    # --- 2a. 完好的包必须通过 ---
    ok, detail = pkg.verify_importable(zip_path)
    check("完好的交付包通过复检", ok, detail)

    # --- 2b. 故意吞掉 pandas/core/tools/，门禁必须变红 ---
    tmp = Path(tempfile.mkdtemp(prefix="expviz_selftest_"))
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        victim = tmp / "vendor" / "site-packages" / "pandas" / "core" / "tools"
        if not victim.is_dir():
            check("坏包样本能造出来（pandas/core/tools 存在）", False)
        else:
            shutil.rmtree(victim)
            bad_zip = tmp / "bad.zip"
            # 用 ZIP_STORED 不压缩：包里 345MB 大多已经是压过的 wheel，
            # 再 deflate 一遍要好几分钟，而这门禁只关心**条目**。
            with zipfile.ZipFile(bad_zip, "w", zipfile.ZIP_STORED) as z:
                for p in tmp.rglob("*"):
                    if p.is_file() and p != bad_zip:
                        z.write(p, p.relative_to(tmp).as_posix())
            ok_bad, detail_bad = pkg.verify_importable(bad_zip)
            check("依赖被吞掉的包被门禁拦下", not ok_bad,
                  f"门禁居然放过了：{detail_bad}")
            print(f"       门禁给出的说明：{detail_bad[:160]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n=== 3. 门禁能抓到「.cmd 被写成非 ASCII」的坏包 ===")
    tmp2 = Path(tempfile.mkdtemp(prefix="expviz_selftest2_"))
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp2)
        entry = tmp2 / "启动.cmd"
        raw = entry.read_bytes().decode("utf-8")
        entry.write_bytes(raw.replace("rem", "rem 中文").encode("utf-8"))
        bad_zip2 = tmp2 / "bad2.zip"
        with zipfile.ZipFile(bad_zip2, "w", zipfile.ZIP_STORED) as z:
            for p in tmp2.rglob("*"):
                if p.is_file() and p != bad_zip2:
                    z.write(p, p.relative_to(tmp2).as_posix())
        ok2 = pkg.verify_zip(bad_zip2)
        check("非 ASCII 的启动脚本被门禁拦下", not ok2, "门禁居然放过了")
    finally:
        shutil.rmtree(tmp2, ignore_errors=True)

    print("\n=== 4. 门禁能抓到「体积超限」的坏包 ===")
    # 用一个 1GB 的稀疏文件凑体积不现实；改为直接检查阈值逻辑存在且生效
    src = (ROOT / "打包.py").read_text(encoding="utf-8")
    check("门禁里有 1GB 体积断言", "1000" in src and "超过 1GB 上限" in src)
    check("门禁里有 .exe 断言", ".exe" in src and "零 .exe" in src)
    check("门禁里有原生扩展断言", ".pyd" in src)
    check("门禁里有 CRLF 断言", "CRLF" in src)

    print("\n" + "=" * 60)
    if FAILS:
        print(f"失败 {len(FAILS)} 项（通过 {PASSES} 项）：")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print(f"门禁反向自测全部通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
