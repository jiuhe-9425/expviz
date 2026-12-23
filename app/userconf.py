# -*- coding: utf-8 -*-
"""
用户偏好（目前只有界面语言）与状态文件读写。

**状态文件只有一个**，启动器（launcher.py）和界面（main.py）都读写它，
避免两处各存一份、互相看不见。
"""
from __future__ import annotations

import json
from pathlib import Path

import i18n

# 状态文件放在软件根目录（与 launcher.py 同级）
ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / ".state.json"


def load_state() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(state: dict) -> None:
    try:
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    except Exception:
        pass


def get_lang(default: str | None = None) -> str:
    """
    当前语言：
    1. 状态文件里存过 → 用存的
    2. 否则用系统语言猜
    3. 系统语言判断不出来 → 用 default 或中文
    """
    saved = load_state().get("lang")
    if saved in i18n.LANG_NAMES:
        return saved
    detected = i18n.detect_lang()
    if default and default in i18n.LANG_NAMES:
        return default
    return detected


def set_lang(lang: str) -> None:
    if lang not in i18n.LANG_NAMES:
        return
    state = load_state()
    state["lang"] = lang
    save_state(state)
