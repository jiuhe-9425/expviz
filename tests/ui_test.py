# -*- coding: utf-8 -*-
"""
界面级验证：用 Streamlit 官方的 AppTest 以「真实用户」的方式跑一遍。

健康检查只能证明服务器活着，证明不了界面能跑。
这一份模拟的是：载入数据 → 选图表 → 出图 → 换样式 → 切标签页。

断言的是**用户看到的东西**（图表配置摘要、列识别表、生成的源码），
不是内部函数返回值。

说明：Streamlit 的 AppTest 不支持 file_uploader / download_button 这两个元素类型，
所以「上传」这一步用应用自带的示例数据入口（session_state["use_sample"]）驱动 ——
走的是完全相同的读取→清洗→识别→绘图→导出链路。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAIL = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  [OK]   {name}")
    else:
        print(f"  [FAIL] {name} {detail}")
        FAIL.append(name)


def all_text(at) -> str:
    """把界面上所有可读文本拼起来。

    注意：摘要类内容用的是 st.caption / st.info / st.warning，
    只看 at.markdown 会漏掉一大半。
    """
    chunks = []
    for accessor in ("markdown", "caption", "text", "info", "warning", "error",
                     "success", "header", "subheader", "title"):
        try:
            for el in getattr(at, accessor):
                v = getattr(el, "value", "")
                if isinstance(v, str):
                    chunks.append(v)
        except Exception:
            pass
    return "\n".join(chunks)


def main() -> int:
    from streamlit.testing.v1 import AppTest

    app_path = ROOT / "app" / "main.py"
    print(f"\n=== 界面级验证：{app_path} ===")

    at = AppTest.from_file(str(app_path), default_timeout=180)
    at.run()
    check("应用能加载（无脚本异常）", not at.exception, str(at.exception))

    # --- 1. 空状态 ---
    md_all = all_text(at)
    btn_labels = " ".join(b.label for b in at.button)
    check("空数据时显示引导文案", "实验数据可视化工具" in md_all)
    check("空数据时提供示例数据入口", "示例数据" in btn_labels, btn_labels)

    # --- 2. 载入数据（走示例数据入口，与上传同一条链路）---
    at.session_state["use_sample"] = True
    at.run()
    check("载入数据后无脚本异常", not at.exception, str(at.exception))

    md_all = all_text(at)
    check("显示数据来源", "示例数据" in md_all, md_all[:200])
    check("显示图表配置摘要", "当前配置" in md_all or "图表类型" in md_all)
    check("显示字体/配色信息", "字体" in md_all)

    # --- 3. 列识别结果表 ---
    dfs = [at.dataframe[i].value for i in range(len(at.dataframe))]
    check("有数据表渲染", len(dfs) >= 2, f"{len(dfs)} 个")
    if dfs:
        joined = "\n".join(d.to_csv() for d in dfs)
        check("列识别表里有「数值列」", "数值列" in joined)
        check("列识别表里有「分组列」", "分组列" in joined)

    # --- 4. 生成的 Python 源码出现在界面里 ---
    codes = [at.code[i].value for i in range(len(at.code))]
    check("导出页有源码", len(codes) >= 1, f"{len(codes)} 个")
    if codes:
        src = codes[0]
        check("源码含 matplotlib", "matplotlib" in src)
        check("源码含绘图主体", "fig, ax = plt.subplots" in src or "plt.subplots" in src)
        check("源码含导出语句", "savefig" in src)
        check("源码含中文标题注释", "自动生成" in src)

    # --- 5. 五种图表逐个切换 ---
    labels = at.sidebar.selectbox[0].options
    for label in ["折线图", "柱状图", "散点图", "热图", "箱线图"]:
        at.sidebar.selectbox[0].select(label).run()
        ok = not at.exception
        md = all_text(at)
        check(f"切到「{label}」正常出图", ok and "当前配置" in md, str(at.exception))

    # --- 6. 换配色 / 字号 / 画布 ---
    at.sidebar.selectbox[0].select("折线图").run()
    at.sidebar.selectbox[1].select("灰度印刷安全").run()
    check("换配色正常", not at.exception, str(at.exception))
    at.sidebar.selectbox[2].select("期刊终稿（紧凑 5-8pt）").run()
    check("换字号正常", not at.exception, str(at.exception))
    at.sidebar.selectbox[4].select("期刊单栏（85mm）").run()
    check("换画布尺寸正常", not at.exception, str(at.exception))

    # --- 7. 分组均值热图需要分组列 ---
    at.sidebar.selectbox[0].select("热图").run()
    radios = at.sidebar.radio
    check("热图提供两种模式", len(radios) >= 1, f"{len(radios)} 个")

    print("\n" + "=" * 60)
    if FAIL:
        print(f"失败 {len(FAIL)} 项：")
        for f in FAIL:
            print(f"  - {f}")
        return 1
    print("界面级验证全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
