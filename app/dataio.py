# -*- coding: utf-8 -*-
"""
实验原始数据：读取 → 清洗 → 列角色识别。

面向「不懂计算机技术的老师和学生」，所以：
- 中文 CSV（GBK/GB18030 编码）必须能直接打开，不能要求用户另存为 UTF-8
- 数值列 / 分组列要自动认出来，用户不该被迫手动指定
- 清洗动作要**看得见**（报告），而不是悄悄改掉数据
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import i18n

# CSV 编码候选。utf-8 放前面，GB18030 兜底中文 Excel 导出的 CSV。
ENCODINGS = ["utf-8-sig", "utf-8", "gb18030", "gbk", "big5", "latin1"]

# 纯数字（可带千分位 / 百分号 / 科学计数法）
_PURE_NUM = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?\s*%?$")
# 数字 + 单位，如 "12.5 mg" / "0.8 mmol/L"
_NUM_UNIT = re.compile(r"^([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*(%|[^\d\s]{1,12})$")
# 列名里的单位，如 "存活率(%)" / "浓度(mmol/L)" / "温度【℃】"
_NAME_UNIT = re.compile(r"[（(\[【]\s*([^）)\]】]{1,12}?)\s*[）)\]】]\s*$")
# 列名里的时间单位（不算数值指标单位）
_TIME_UNIT = {"h", "hr", "hrs", "hour", "hours", "min", "s", "sec", "d", "day", "days",
              "w", "week", "weeks", "m", "mo", "month", "months", "t", "r", "rep"}

_TIME_HINT = re.compile(
    r"(时间|date|time|day|week|month|hour|天|日|周|月|小时|分钟|轮次|序号|重复|rep|replicate)",
    re.IGNORECASE,
)


# ===================================================================== 数据结构
@dataclass
class LoadResult:
    df: pd.DataFrame
    source: str = ""
    sheet: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


@dataclass
class CleanReport:
    original_rows: int = 0
    original_cols: int = 0
    final_rows: int = 0
    final_cols: int = 0
    renamed: List[Tuple[str, str]] = field(default_factory=list)
    dropped_duplicates: int = 0
    numeric_converted: List[str] = field(default_factory=list)
    unit_found: Dict[str, str] = field(default_factory=dict)
    missing_before: Dict[str, int] = field(default_factory=dict)
    missing_after: Dict[str, int] = field(default_factory=dict)
    infinite_removed: int = 0
    numeric_coerced: Dict[str, int] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)


@dataclass
class ColumnRoles:
    numeric: List[str] = field(default_factory=list)
    categorical: List[str] = field(default_factory=list)
    time: List[str] = field(default_factory=list)
    text: List[str] = field(default_factory=list)
    group_candidates: List[str] = field(default_factory=list)
    x_candidates: List[str] = field(default_factory=list)
    y_candidates: List[str] = field(default_factory=list)


# ===================================================================== 读取
def _sniff_encoding(data: bytes) -> str:
    for enc in ENCODINGS:
        try:
            data.decode(enc)
            return enc
        except (UnicodeDecodeError, LookupError):
            continue
    return "utf-8"


def _read_csv_bytes(data: bytes, enc: str) -> pd.DataFrame:
    """先按逗号试；只有一列时再用分隔符嗅探。"""
    try:
        df = pd.read_csv(io.BytesIO(data), sep=",", encoding=enc, skipinitialspace=True)
        if df.shape[1] > 1:
            return df
    except Exception:
        pass
    return pd.read_csv(io.BytesIO(data), sep=None, engine="python",
                       encoding=enc, skipinitialspace=True)


def read_upload(name: str, data: bytes, lang: str = "zh") -> LoadResult:
    """按扩展名读取上传的文件。抛出的异常信息面向普通用户，可操作且分语言。"""
    lower = (name or "").lower()
    warnings: List[str] = []
    notes: List[str] = []

    if lower.endswith((".xlsx", ".xlsm", ".xltx")):
        buf = io.BytesIO(data)
        try:
            book = pd.ExcelFile(buf, engine="openpyxl")
        except Exception as exc:
            raise ValueError(i18n.tr("err_excel_open", lang, err=exc)) from exc
        sheet = book.sheet_names[0]
        df = pd.read_excel(io.BytesIO(data), sheet_name=sheet, engine="openpyxl")
        if len(book.sheet_names) > 1:
            notes.append(i18n.tr("note_excel_sheets", lang,
                                  n=len(book.sheet_names), name=sheet))
        notes.append(i18n.tr("note_excel_blank", lang))
        return LoadResult(df=df, source=name, sheet=sheet, warnings=warnings, notes=notes)

    if lower.endswith(".xls"):
        try:
            df = pd.read_excel(io.BytesIO(data), sheet_name=0, engine="xlrd")
        except Exception as exc:
            raise ValueError(i18n.tr("err_xls_open", lang, err=exc)) from exc
        notes.append(i18n.tr("note_xls_first", lang))
        return LoadResult(df=df, source=name, sheet=None, warnings=warnings, notes=notes)

    if lower.endswith((".csv", ".txt", ".tsv")):
        enc = _sniff_encoding(data)
        try:
            df = _read_csv_bytes(data, enc)
        except Exception as exc:
            raise ValueError(i18n.tr("err_csv_parse", lang, err=exc)) from exc
        if enc.lower() not in ("utf-8", "utf-8-sig"):
            notes.append(i18n.tr("note_encoding", lang, enc=enc))
        return LoadResult(df=df, source=name, sheet=None, warnings=warnings, notes=notes)

    raise ValueError(i18n.tr("err_unsupported", lang))


# ===================================================================== 清洗
def _clean_col_name(name: object, idx: int, used: set, lang: str = "zh") -> str:
    s = str(name)
    s = re.sub(r"[\r\n\t]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s or s.lower().startswith("unnamed"):
        s = i18n.tr("col_fallback", lang, n=idx + 1)
    base, n = s, 2
    while s in used:
        s = f"{base}_{n}"
        n += 1
    used.add(s)
    return s


def _unit_from_name(col: str) -> Optional[str]:
    """
    从列名里取单位：如 "存活率(%)" → "%"，"浓度(mmol/L)" → "mmol/L"。

    实验数据里单位**通常写在表头**而不是每个单元格里（"存活率(%)" 的值是 72.34，
    不是 "72.34%"）。只看单元格会漏掉，必须同时看列名。
    """
    m = _NAME_UNIT.search(str(col))
    if not m:
        return None
    unit = m.group(1).strip()
    if not unit or unit.lower() in _TIME_UNIT:
        return None
    return unit


def _looks_numeric(s: pd.Series) -> Tuple[bool, Optional[str]]:
    """
    判断一列是不是「数值列」。
    返回 (是否数值列, 统一单位)。仅当非空值里 >=80% 匹配才认定为数值列，
    避免把「第 3 组」这类文本列误判成数值。
    """
    vals = s.dropna().astype(str).str.strip()
    vals = vals[vals != ""]
    if len(vals) == 0:
        return False, None

    # 先看是不是纯数字
    pure = vals.map(lambda v: bool(_PURE_NUM.match(v)))
    if pure.mean() >= 0.8:
        return True, ("%" if vals.str.endswith("%").all() else None)

    # 再看是不是「数字 + 统一单位」
    parsed = vals.map(lambda v: _NUM_UNIT.match(v))
    ok = parsed.map(lambda m: m is not None)
    if ok.mean() >= 0.8:
        units = {m.group(2) for m in parsed[ok]}
        if len(units) == 1:
            return True, units.pop()
    return False, None


def _to_number(s: pd.Series) -> pd.Series:
    t = s.astype(str).str.strip()
    t = t.str.replace(",", "", regex=False)
    t = t.str.replace("%", "", regex=False)
    t = t.map(lambda v: _NUM_UNIT.match(v).group(1) if _NUM_UNIT.match(v) else v)
    t = t.str.replace(r"[^0-9\.\-\+eE]", "", regex=True)
    return pd.to_numeric(t, errors="coerce")


def _pick_fill_group(df: pd.DataFrame) -> Optional[str]:
    """
    挑一个用来算「组内均值」的分组列。没有合适的就返回 None。

    组内均值比整列均值科学得多：对照组缺失的值被实验组的均值填上，
    会直接把两组之间的差异抹平。生物实验里分组列几乎总是存在。
    """
    try:
        roles = detect_roles(df)
    except Exception:
        return None
    for col in roles.group_candidates:
        if col in df.columns and df[col].nunique(dropna=True) > 1:
            return col
    return None


def _fill_numeric(series: pd.Series, group: Optional[str],
                  frame: pd.DataFrame) -> pd.Series:
    """
    数值列填缺失值：
    - 有分组列 → **组内均值**
    - 没有分组列 → 整列均值
    组内均值算不出来的行（分组本身缺失等）退回整列均值，不留空洞。
    """
    if group and group in frame.columns and group != series.name:
        try:
            means = frame.groupby(group, dropna=True)[series.name].transform("mean")
            filled = series.fillna(means)
            if filled.isna().any():
                filled = filled.fillna(series.mean())
            return filled
        except Exception:
            return series.fillna(series.mean())
    return series.fillna(series.mean())


def clean_table(df: pd.DataFrame,
                missing_strategy: str = "keep",
                drop_duplicates: bool = True,
                lang: str = "zh") -> Tuple[pd.DataFrame, CleanReport]:
    """
    基础数据清洗。

    missing_strategy:
        keep   —— 保留缺失（绘图时跳过，箱线图/散点最常用）
        drop   —— 丢弃含缺失的行
        fill   —— 数值列用**组内均值**填充（没有分组列时退回整列均值），
                   文本列用「缺失」填充
    """
    rep = CleanReport()
    rep.original_rows, rep.original_cols = df.shape
    out = df.copy()

    # 1) 列名
    used: set = set()
    new_names = []
    for i, c in enumerate(out.columns):
        nn = _clean_col_name(c, i, used, lang)
        if nn != str(c):
            rep.renamed.append((str(c), nn))
        new_names.append(nn)
    out.columns = new_names
    if rep.renamed:
        rep.notes.append(i18n.tr("clean_note_names", lang, n=len(rep.renamed)))

    # 2) 重复行
    if drop_duplicates:
        before = len(out)
        out = out.drop_duplicates()
        rep.dropped_duplicates = before - len(out)
        if rep.dropped_duplicates:
            rep.notes.append(i18n.tr("clean_note_dup", lang,
                                      n=rep.dropped_duplicates))

    # 3) 类型转换 + 单位识别
    for col in out.columns:
        is_obj = out[col].dtype == object or str(out[col].dtype).startswith("str")
        unit = None
        if is_obj:
            ok, unit = _looks_numeric(out[col])
            if ok:
                # 记一下有多少原始值**没能**转成数字（80% 阈值放行的列里
                # 剩下的非数值会被 to_numeric 变成 NaN）。
                # 不说出来的话，用户会以为那些值本来就没填。
                before_na = int(out[col].isna().sum())
                out[col] = _to_number(out[col])
                coerced = int(out[col].isna().sum()) - before_na
                if coerced > 0:
                    rep.numeric_coerced[col] = coerced
                rep.numeric_converted.append(col)
        # 单位识别要覆盖**已经是数值型**的列：
        # CSV 里的 "存活率(%)" 值是 72.34，pandas 直接读成 float64，
        # 根本不会进上面的对象分支 —— 单位会悄悄丢掉。
        if not unit:
            unit = _unit_from_name(col)
        if unit:
            rep.unit_found[col] = unit
    if rep.numeric_converted:
        rep.notes.append(i18n.tr(
            "clean_note_numeric", lang, n=len(rep.numeric_converted),
            cols="、".join(rep.numeric_converted[:8])
                 + (i18n.tr("clean_note_more", lang)
                    if len(rep.numeric_converted) > 8 else "")))
    if rep.numeric_coerced:
        joiner = "、" if lang == "zh" else ", "
        rep.notes.append(i18n.tr(
            "clean_note_coerced", lang, n=sum(rep.numeric_coerced.values()),
            cols=joiner.join(list(rep.numeric_coerced)[:8])
                 + (i18n.tr("clean_note_more", lang)
                    if len(rep.numeric_coerced) > 8 else "")))

    # 4) 缺失值
    rep.missing_before = {c: int(out[c].isna().sum()) for c in out.columns}
    rep.missing_after = dict(rep.missing_before)

    if missing_strategy == "drop":
        out = out.dropna()
        rep.missing_after = {c: 0 for c in out.columns}
        rep.notes.append(i18n.tr("clean_note_drop_missing", lang))
    elif missing_strategy == "fill":
        # 索引先归位：组内均值靠 groupby/transform 算，结果按索引对齐；
        # 原始索引有重复标签时 fillna 会直接报错。
        out = out.reset_index(drop=True)
        group = _pick_fill_group(out)
        for col in out.columns:
            if out[col].isna().any():
                if pd.api.types.is_numeric_dtype(out[col]):
                    out[col] = _fill_numeric(out[col], group, out)
                else:
                    out[col] = out[col].fillna(i18n.tr("fill_placeholder", lang))
        rep.missing_after = {c: int(out[c].isna().sum()) for c in out.columns}
        if group:
            rep.notes.append(i18n.tr("clean_note_fill_group", lang, g=group))
        else:
            rep.notes.append(i18n.tr("clean_note_fill", lang))

    # 5) 无穷值
    inf_cols = [c for c in out.columns if pd.api.types.is_numeric_dtype(out[c])]
    if inf_cols:
        mask = pd.Series(False, index=out.index)
        for c in inf_cols:
            mask |= np.isinf(out[c].fillna(0))
        n = int(mask.sum())
        if n:
            rep.infinite_removed = n
            out = out[~mask]
            rep.notes.append(i18n.tr("clean_note_inf", lang, n=n))

    rep.final_rows, rep.final_cols = out.shape
    out = out.reset_index(drop=True)
    return out, rep


# ===================================================================== 列识别
def _is_time_like(name: str, s: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(s):
        return True
    if _TIME_HINT.search(str(name)):
        # 名称像时间，且内容能当数字/日期解析
        return True
    return False


def detect_roles(df: pd.DataFrame, max_group_levels: int = 15) -> ColumnRoles:
    """自动识别数值列 / 分组列 / 时间列。"""
    roles = ColumnRoles()
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_datetime64_any_dtype(s):
            roles.time.append(col)
            roles.x_candidates.append(col)
            continue
        if pd.api.types.is_bool_dtype(s):
            roles.categorical.append(col)
            continue
        if pd.api.types.is_numeric_dtype(s):
            roles.numeric.append(col)
            roles.y_candidates.append(col)
            continue
        # object
        nun = s.nunique(dropna=True)
        if _is_time_like(col, s):
            roles.time.append(col)
            roles.x_candidates.append(col)
        elif nun <= max_group_levels and nun >= 1:
            roles.categorical.append(col)
        else:
            roles.text.append(col)

    # 分组候选：基数 2..max 的分类列；再按「基数小 = 更像分组」排序
    cands = [c for c in roles.categorical
             if 2 <= df[c].nunique(dropna=True) <= max_group_levels]
    roles.group_candidates = sorted(cands, key=lambda c: df[c].nunique(dropna=True))

    # x 候选：时间列优先，其次分类列（**含分组列**），最后数值列
    #
    # 之前把 group_candidates 排除在外 —— 而 group_candidates 恰好就是
    # 「分组」这种最常见的列（基数 2–15 的分类列）。
    # 结果「按处理组画柱状图」根本做不到：分组列不在候选里，
    # 只能拿数值列去当 X 轴，交互非常不直观。
    # 分组列和 X 轴并不互斥：用户可以把同一列当分组用，也可以只当 X 用。
    roles.x_candidates = list(roles.time) + \
        list(roles.categorical) + \
        list(roles.numeric)
    # 去重保序
    seen, uniq = set(), []
    for c in roles.x_candidates:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    roles.x_candidates = uniq
    return roles


def summarize(df: pd.DataFrame, lang: str = "zh") -> pd.DataFrame:
    """给用户看的列清单：类型 / 缺失 / 唯一值 / 角色。"""
    roles = detect_roles(df)
    rows = []
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_numeric_dtype(s):
            role = i18n.tr("role_numeric", lang)
        elif col in roles.group_candidates:
            role = i18n.tr("role_group", lang)
        elif col in roles.time:
            role = i18n.tr("role_time", lang)
        elif col in roles.categorical:
            role = i18n.tr("role_categorical", lang)
        else:
            role = i18n.tr("role_text", lang)
        rows.append({
            i18n.tr("sum_col_name", lang): col,
            i18n.tr("sum_col_type", lang): str(s.dtype),
            i18n.tr("sum_col_role", lang): role,
            i18n.tr("sum_missing", lang): int(s.isna().sum()),
            i18n.tr("sum_missing_rate", lang): f"{(s.isna().mean() * 100):.1f}%",
            i18n.tr("sum_unique", lang): int(s.nunique(dropna=True)),
        })
    return pd.DataFrame(rows)
