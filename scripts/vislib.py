#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vislib.py — 科研数据可视化可复用工具库
========================================

用途：把「原始数据表 → 可投稿图件」链条中的高频操作固化为函数，供 Agent 直接调用，
保证不同案例、不同运行下口径一致、结果可复现。

依赖：numpy, pandas, matplotlib（scipy 可选，用于正态性/统计检验时需安装）

用法（评测运行时先把本文件复制到 /app/work/）：
    import vislib
    df = vislib.read_any("/input/data.csv")
    report = vislib.audit(df)
    cleaned, log = vislib.clean(df, [("col", "drop_missing", "数据字典要求无缺失")])
    fig, ax = vislib.new_figure(cols=1, ratio=0.75)
    ...
    vislib.export_figure(fig, "fig1_strength_vs_age", formats=("pdf", "svg", "png"), dpi=300)

所有函数均为纯文本可读、无副作用（除 export 写入文件外），便于人工复核。
"""

from __future__ import annotations

import io
import json
import math
import os
import sqlite3
import warnings
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt

# ----------------------------------------------------------------------------
# 0. 读入（多格式 + 中文编码兜底）
# ----------------------------------------------------------------------------

_ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "latin-1")


def read_any(path: str, **kwargs: Any) -> pd.DataFrame:
    """按扩展名读取 CSV/TSV/Excel/SQLite/JSON；CSV 自动尝试常见编码（含中文）。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path, **kwargs)
    if ext in (".json",):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            # 约定：{"data": [...], "columns": [...]} 或 {"data": [...]}
            if "data" in data and isinstance(data["data"], list):
                return pd.DataFrame(data["data"], columns=data.get("columns"))
            # 单表字典：key 为列名
            return pd.DataFrame(data)
        return pd.DataFrame(data)
    if ext in (".sqlite", ".sqlite3", ".db"):
        return _read_sqlite(path, **kwargs)
    # 默认按分隔符 CSV
    sep = kwargs.pop("sep", "\t" if ext == ".tsv" else ",")
    for enc in _ENCODINGS:
        try:
            return pd.read_csv(path, sep=sep, encoding=enc, **kwargs)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"无法以任何常见编码读取 {path}")


def _read_sqlite(path: str, table: Optional[str] = None, query: Optional[str] = None,
                 **_: Any) -> pd.DataFrame:
    """读取 SQLite：缺省返回第一个表；可指定 table 或 query。"""
    con = sqlite3.connect(path)
    try:
        if query:
            return pd.read_sql_query(query, con)
        tables = pd.read_sql_query(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
            con,
        )["name"].tolist()
        if not tables:
            raise ValueError(f"数据库 {path} 中没有用户表")
        target = table or tables[0]
        return pd.read_sql_query(f'SELECT * FROM "{target}"', con)
    finally:
        con.close()


# ----------------------------------------------------------------------------
# 1. 数据口径审计（只读，不修改）
# ----------------------------------------------------------------------------


def _is_numeric(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def data_type(s: pd.Series) -> str:
    """粗分列类型：continuous / ordinal / categorical / datetime / boolean / text。"""
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if _is_numeric(s):
        return "continuous"
    nunique = s.nunique(dropna=True)
    n = len(s)
    if nunique <= max(2, min(20, n * 0.05)):
        return "categorical"
    return "text"


def audit(df: pd.DataFrame) -> Dict[str, Any]:
    """返回口径审计报告：类型、缺失、重复、疑似离群点、类别频次。"""
    report: Dict[str, Any] = {
        "n_rows": int(len(df)),
        "n_cols": int(len(df.columns)),
        "duplicate_rows": int(df.duplicated().sum()),
        "columns": {},
    }
    for col in df.columns:
        s = df[col]
        info: Dict[str, Any] = {
            "dtype": str(s.dtype),
            "type": data_type(s),
            "missing": int(s.isna().sum()),
            "unique": int(s.nunique(dropna=True)),
        }
        if _is_numeric(s):
            q1, q3 = s.quantile([0.25, 0.75])
            iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            info["outliers_iqr"] = int(((s < lo) | (s > hi)).sum())
            info["q1"] = float(q1)
            info["q3"] = float(q3)
            info["min"] = float(s.min()) if not s.isna().all() else None
            info["max"] = float(s.max()) if not s.isna().all() else None
        elif info["type"] == "categorical":
            info["value_counts"] = {str(k): int(v) for k, v in s.value_counts(dropna=True).items()}
        report["columns"][str(col)] = info
    return report


def audit_markdown(report: Dict[str, Any]) -> str:
    """把 audit 报告渲染为 Markdown，供写入日志。"""
    lines = [
        f"# 数据口径审计",
        f"- 行数：{report['n_rows']}；列数：{report['n_cols']}；重复行：{report['duplicate_rows']}",
        "",
        "| 列 | 类型 | 缺失 | 唯一值 | 备注 |",
        "|-|-|-|-|-|",
    ]
    for col, info in report["columns"].items():
        note = ""
        if info.get("outliers_iqr"):
            note += f"疑似离群 {info['outliers_iqr']}（IQR 法）"
        if info.get("value_counts") and len(info["value_counts"]) <= 12:
            note += " 类别: " + ", ".join(f"{k}={v}" for k, v in info["value_counts"].items())
        lines.append(
            f"| {col} | {info['type']} | {info['missing']} | {info['unique']} | {note} |"
        )
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# 2. 清洗（显式规则 + 留痕）
# ----------------------------------------------------------------------------

_ALLOWED_ACTIONS = {
    "drop_missing",
    "impute_median",
    "impute_mean",
    "impute_mode",
    "clip_winsor",
    "drop_duplicates",
    "cast",
    "drop_row",
}


def clean(df: pd.DataFrame, rules: Sequence[Tuple[str, str, str]]) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """按显式规则清洗。rules: [(列名, 动作, 理由), ...]。返回 (清洗后数据, 日志)。

    动作：
      drop_missing    —— 删除该列缺失所在行
      impute_median   —— 中位数填补（偏态/有离群）
      impute_mean     —— 均值填补（近似正态）
      impute_mode     —— 众数填补（分类）
      clip_winsor     —— IQR 截尾（1.5 倍 IQR 之外 clamp）
      drop_duplicates —— 删除完全重复行
      cast            —— 转数值/日期（理由中写目标类型，如 "float64"）
      drop_row        —— 按条件删行（列名传 None，理由写 pandas query 字符串）
    """
    out = df.copy()
    log: List[Dict[str, Any]] = []
    for col, action, reason in rules:
        if action not in _ALLOWED_ACTIONS:
            raise ValueError(f"未知动作 {action!r}；允许：{sorted(_ALLOWED_ACTIONS)}")
        before = len(out)
        if action == "drop_missing":
            out = out.dropna(subset=[col])
        elif action == "impute_median":
            out[col] = out[col].fillna(out[col].median())
        elif action == "impute_mean":
            out[col] = out[col].fillna(out[col].mean())
        elif action == "impute_mode":
            out[col] = out[col].fillna(out[col].mode().iloc[0] if not out[col].mode().empty else np.nan)
        elif action == "clip_winsor":
            q1, q3 = out[col].quantile([0.25, 0.75])
            iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            out[col] = out[col].clip(lo, hi)
        elif action == "drop_duplicates":
            out = out.drop_duplicates()
        elif action == "cast":
            out[col] = pd.to_numeric(out[col], errors="coerce") if reason in ("float64", "int64", "numeric") \
                else pd.to_datetime(out[col], errors="coerce")
        elif action == "drop_row":
            if reason:
                out = out.query(reason)
        after = len(out)
        log.append({"column": col, "action": action, "reason": reason,
                    "rows_before": before, "rows_after": after,
                    "changed_rows": before - after})
    return out, log


def cleaning_log_markdown(log: List[Dict[str, Any]]) -> str:
    lines = ["# 清洗日志", "", "| 列 | 动作 | 理由 | 前 | 后 | 变化 |",
             "|-|-|-|-|-|-|"]
    for e in log:
        lines.append(f"| {e['column']} | {e['action']} | {e['reason']} | "
                     f"{e['rows_before']} | {e['rows_after']} | {e['changed_rows']} |")
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# 3. 图表选择（数据类型 × 分析目的）
# ----------------------------------------------------------------------------


def chart_choice(x_type: str, y_type: Optional[str], goal: str,
                 n_categories: Optional[int] = None) -> Dict[str, str]:
    """返回推荐图型与不推荐图型及其理由。x_type/y_type ∈ continuous/categorical/datetime。"""
    discouraged = {}
    if x_type == "categorical" and goal in ("comparison", "composition") and n_categories and n_categories <= 5:
        if goal == "composition":
            rec = "stacked_bar"
        else:
            rec = "bar"
        if goal == "comparison":
            discouraged["pie"] = "角度/面积比较不精确；无序分类比较用条形（长度）"
    elif x_type == "categorical":
        rec = "horizontal_bar" if n_categories and n_categories > 8 else "bar"
        discouraged["pie"] = "类别过多时饼图不可读"
    elif x_type == "datetime":
        rec = "line"
        discouraged["bar"] = "时间序列应保留顺序，用折线而非并列柱"
    elif x_type == "continuous":
        if goal == "distribution":
            rec = "histogram"
        elif goal == "correlation":
            rec = "scatter_regression"
        elif goal == "trend":
            rec = "scatter_smooth"
        elif goal == "comparison" and y_type == "continuous":
            rec = "scatter"
        else:
            rec = "scatter"
    else:
        rec = "scatter"
    return {"recommended": rec, "discouraged": discouraged}


# ----------------------------------------------------------------------------
# 4. 配色（色盲友好 + 灰度可辨）
# ----------------------------------------------------------------------------

# Okabe–Ito 色盲安全定性色板（8 色，RGB 0-255）
OKABE_ITO_RGB = np.array([
    [0, 114, 178],    # 蓝
    [230, 159, 0],    # 橙
    [0, 158, 115],    # 绿
    [204, 121, 167],  # 紫红
    [86, 180, 233],   # 天蓝
    [213, 94, 0],     # 朱红
    [240, 228, 66],   # 黄
    [0, 0, 0],        # 黑
], dtype=float) / 255.0


def okabe_ito(n: int = 8) -> List[str]:
    """返回 Okabe–Ito 前 n 色的 hex 列表。"""
    n = min(n, len(OKABE_ITO_RGB))
    return [matplotlib.colors.rgb2hex(c) for c in OKABE_ITO_RGB[:n]]


def categorical_palette(n: int) -> List[str]:
    """分类色板：≤8 用 Okabe–Ito；更多时循环并加形状区分。"""
    base = okabe_ito(min(n, 8))
    if n <= 8:
        return base
    return [base[i % 8] for i in range(n)]


def grayscale_luminance(hex_color: str) -> float:
    """返回颜色的感知亮度（0-1），用于灰度可辨性检查。"""
    c = matplotlib.colors.to_rgb(hex_color)
    # ITU-R BT.709 亮度
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def grayscale_check(hex_colors: Sequence[str], min_delta: float = 0.15) -> List[str]:
    """检查相邻系列灰度亮度差是否足够；返回不满足的警告列表。"""
    warnings_list = []
    lum = [grayscale_luminance(c) for c in hex_colors]
    for i in range(1, len(lum)):
        if abs(lum[i] - lum[i - 1]) < min_delta:
            warnings_list.append(
                f"色 {i} 与 {i-1} 灰度亮度差 {abs(lum[i]-lum[i-1]):.3f} < {min_delta}，灰度打印可能不可分"
            )
    return warnings_list


def cvd_simulate(rgb: Sequence[float], kind: str = "deuteranopia") -> Tuple[float, float, float]:
    """红绿/蓝黄色盲模拟（Brettel 1997 简化的线性变换）。kind: deuteranopia/protanopia/tritanopia。"""
    r, g, b = [float(x) for x in rgb]
    if kind in ("deuteranopia", "protanopia"):
        # 红绿混淆简化近似
        return (0.5 * r + 0.5 * g, 0.5 * r + 0.5 * g, b)
    if kind == "tritanopia":
        return (r, 0.5 * g + 0.5 * b, 0.5 * g + 0.5 * b)
    return (r, g, b)


# ----------------------------------------------------------------------------
# 5. 图幅与导出（期刊栏宽 + 字体嵌入 + 300 dpi）
# ----------------------------------------------------------------------------

# 期刊栏宽（英寸）：单栏/1.5 栏/双栏
COLUMN_WIDTHS = {1: 3.5, 1.5: 5.5, 2: 7.0}


def figure_size(cols: float = 1, ratio: float = 0.75) -> Tuple[float, float]:
    """按期刊栏宽返回 (宽, 高) 英寸。ratio = 高/宽。"""
    width = COLUMN_WIDTHS.get(cols, cols * 3.5) if isinstance(cols, (int, float)) else 3.5
    return float(width), float(width * ratio)


def new_figure(cols: float = 1, ratio: float = 0.75) -> Tuple[plt.Figure, plt.Axes]:
    """新建符合栏宽尺寸的图。"""
    w, h = figure_size(cols, ratio)
    return plt.subplots(figsize=(w, h))


def apply_style():
    """应用内置样式（也可通过 resources/style.mplstyle 的 rcParams 实现）。"""
    plt.rcParams.update({
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "font.size": 7, "axes.labelsize": 7, "axes.titlesize": 7,
        "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
        "axes.grid": True, "grid.alpha": 0.25, "grid.linestyle": "-",
        "axes.spines.top": False, "axes.spines.right": False,
        "lines.linewidth": 1.0, "svg.hashsalt": "vislib",
    })


def export_figure(fig: plt.Figure, stem: str, formats: Sequence[str] = ("pdf", "svg", "png"),
                  dpi: int = 300, outdir: str = ".") -> List[str]:
    """导出矢量 + 位图；矢量嵌字体，PNG 300 dpi。返回写出文件路径列表。"""
    os.makedirs(outdir, exist_ok=True)
    written = []
    for fmt in formats:
        path = os.path.join(outdir, f"{stem}.{fmt}")
        fig.savefig(path, format=fmt, dpi=dpi, bbox_inches="tight")
        written.append(path)
    return written


# ----------------------------------------------------------------------------
# 6. 误差线与图注
# ----------------------------------------------------------------------------


def error_bar(sd: float, n: int, kind: str = "sd", ci_level: float = 0.95) -> float:
    """返回误差线半长。kind: sd / se / ci。ci 用 t 分布。"""
    if n <= 0:
        raise ValueError("n 必须为正整数")
    if kind == "sd":
        return float(sd)
    se = sd / math.sqrt(n)
    if kind == "se":
        return float(se)
    if kind == "ci":
        try:
            from scipy import stats as _st
            tcrit = _st.t.ppf(1 - (1 - ci_level) / 2, df=max(1, n - 1))
        except ImportError:
            tcrit = 1.96
        return float(tcrit * se)
    raise ValueError("kind 必须是 sd / se / ci")


def build_caption(fig_label: str, title: str, n: int, error_kind: str,
                  test: str = "", units: str = "", notes: str = "") -> str:
    """生成独立可读的图注。error_kind: SD/SE/95%CI。"""
    parts = [f"{fig_label}. {title}"]
    parts.append(f"n = {n}")
    if error_kind:
        parts.append(f"误差线为{error_kind}")
    if units:
        parts.append(f"单位：{units}")
    if test:
        parts.append(f"统计：{test}")
    if notes:
        parts.append(f"说明：{notes}")
    return "。".join(parts) + "。"


# ----------------------------------------------------------------------------
# 7. 一致性校验（图上的关键数值必须能回溯到源数据）
# ----------------------------------------------------------------------------


def verify_consistency(reported: Dict[str, float], source: pd.Series,
                       tol: float = 1e-6) -> List[str]:
    """核对报告数值与源数据列的一致性。

    reported: {"mean": 12.3, "median": 11.9, ...} —— 图上/文中声称的统计量
    source: 源数据列
    返回不一致项列表（空列表 = 通过）。
    """
    issues = []
    available = {
        "mean": source.mean(),
        "median": source.median(),
        "std": source.std(ddof=1),
        "min": source.min(),
        "max": source.max(),
        "n": float(source.notna().sum()),
    }
    for key, val in reported.items():
        if key not in available:
            issues.append(f"未知统计量 {key}")
            continue
        if not math.isclose(float(val), float(available[key]), rel_tol=tol, abs_tol=tol):
            issues.append(f"{key}: 报告 {val} ≠ 源数据 {available[key]}")
    return issues


def version_string() -> Dict[str, str]:
    """返回运行时版本信息，写入日志以保证可复现。"""
    import sys
    info = {
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "matplotlib": matplotlib.__version__,
    }
    try:
        import scipy
        info["scipy"] = scipy.__version__
    except ImportError:
        info["scipy"] = "not installed"
    return info


# ----------------------------------------------------------------------------
# 8. 统计辅助（相关 + p 值、标准化 PCA、分组汇总）
# ----------------------------------------------------------------------------


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """返回 (相关系数矩阵, p 值矩阵)。method: pearson / spearman。scipy 缺失时 p 值为 None。"""
    d = df.select_dtypes(include=[np.number])
    corr = d.corr(method=method)
    try:
        import scipy.stats as st  # noqa: F401
    except ImportError:
        return corr, None
    cols = list(d.columns)
    pval = pd.DataFrame(np.ones((len(cols), len(cols))), index=cols, columns=cols)
    for i, ci in enumerate(cols):
        for j in range(i + 1, len(cols)):
            cj = cols[j]
            m = pd.concat([d[ci], d[cj]], axis=1).dropna()
            if len(m) < 3:
                pval.loc[ci, cj] = pval.loc[cj, ci] = np.nan
                continue
            try:
                _, p = st.pearsonr(m[ci], m[cj]) if method == "pearson" else st.spearmanr(m[ci], m[cj])
            except Exception:
                p = np.nan
            pval.loc[ci, cj] = pval.loc[cj, ci] = float(p)
    return corr, pval


def pca_coords(df: pd.DataFrame, n_components: int = 2) -> Tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """标准化后 PCA（numpy SVD，无需 sklearn）。返回 (样本坐标, 载荷, 方差解释率)。"""
    d = df.select_dtypes(include=[np.number]).dropna()
    X = (d - d.mean()) / d.std(ddof=1)   # 标准化：量纲差异大时必需
    U, S, Vt = np.linalg.svd(X.values, full_matrices=False)
    coords = pd.DataFrame(U[:, :n_components] * S[:n_components], index=d.index,
                          columns=[f"PC{i + 1}" for i in range(n_components)])
    loadings = pd.DataFrame(Vt[:n_components].T, index=d.columns,
                            columns=[f"PC{i + 1}" for i in range(n_components)])
    var = (S ** 2) / max(1, X.shape[0] - 1)
    explained = var / var.sum()
    return coords, loadings, explained[:n_components]


def group_summary(df: pd.DataFrame, group_col: str, value_col: str,
                  error_kind: str = "se", ci_level: float = 0.95) -> pd.DataFrame:
    """按组汇总 n/mean/median/sd/se，并给出误差线半长（sd/se/ci）。"""
    g = df.groupby(group_col)[value_col]
    out = pd.DataFrame({
        "n": g.count(),
        "mean": g.mean(),
        "median": g.median(),
        "sd": g.std(ddof=1),
    })
    out["se"] = out["sd"] / np.sqrt(out["n"].clip(lower=1))
    if error_kind == "ci":
        try:
            from scipy import stats as _st
            out["error"] = [_st.t.ppf(1 - (1 - ci_level) / 2, df=max(1, n - 1)) * se
                            for n, se in zip(out["n"], out["se"])]
        except ImportError:
            out["error"] = 1.96 * out["se"]
    elif error_kind == "sd":
        out["error"] = out["sd"]
    else:
        out["error"] = out["se"]
    return out


# ----------------------------------------------------------------------------
# 9. 案例加载与 result.json 保存（保证 output_contract 字段不丢）
# ----------------------------------------------------------------------------


def load_case(path: str) -> Dict[str, Any]:
    """读取 /input/case.json，提取 case_id、数据文件路径、output_contract 字段清单。

    兼容常见字段命名：case_id/id/challenge_id；data/data_path/data_file/dataset/input_file；
    output_contract/expected_output 可为 dict（字段名=说明）或 list（元素含 name）。
    """
    import json as _json
    with open(path, "r", encoding="utf-8") as f:
        case = _json.load(f)

    case_id = case.get("case_id") or case.get("id") or case.get("challenge_id")

    data_path = None
    for k in ("data", "data_path", "data_file", "dataset", "input_file"):
        if k not in case:
            continue
        v = case[k]
        if isinstance(v, str):
            data_path = v
        elif isinstance(v, dict):
            data_path = v.get("path") or v.get("file") or v.get("url")
        if data_path:
            break

    oc = case.get("output_contract") or case.get("expected_output") or {}
    if isinstance(oc, dict):
        required_fields = list(oc.keys())
    elif isinstance(oc, list):
        required_fields = [x.get("name") if isinstance(x, dict) else str(x) for x in oc]
    else:
        required_fields = []

    return {"case_id": case_id, "data_path": data_path,
            "output_contract": oc, "required_fields": required_fields, "raw": case}


def save_result(result: Dict[str, Any], outdir: str = ".",
                required_fields: Optional[Sequence[str]] = None,
                case_id: Any = None) -> str:
    """把 result 与 output_contract 必需字段合并后写 result.json。

    缺失的必需字段填 null，并在 anomalies 里记录（绝不静默省略字段名）。
    """
    import json as _json
    out = dict(result)
    if case_id is not None:
        out.setdefault("case_id", case_id)
    anomalies = list(out.get("anomalies", []) or [])
    missing = [f for f in (required_fields or []) if f not in out]
    for f in missing:
        out[f] = None
    if missing:
        anomalies.append({"kind": "missing_output_contract_field",
                          "detail": "未提供字段，已填 null: " + ", ".join(missing)})
    if anomalies:
        out["anomalies"] = anomalies
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "result.json")
    with open(path, "w", encoding="utf-8") as f:
        _json.dump(out, f, ensure_ascii=False, indent=2)
    return path


# ----------------------------------------------------------------------------
# 10. 显著性检验与正态性
# ----------------------------------------------------------------------------


def normality_test(series: Any, alpha: float = 0.05) -> Optional[Dict[str, Any]]:
    """Shapiro-Wilk 正态性检验；返回 {W, p, normal, n}。scipy 缺失时返回 None。"""
    s = pd.Series(series).dropna()
    if len(s) < 3:
        return None
    try:
        from scipy import stats as _st
        W, p = _st.shapiro(s.values.astype(float))
        return {"W": float(W), "p": float(p), "normal": bool(p >= alpha), "n": int(len(s))}
    except ImportError:
        return None


def anova(df: pd.DataFrame, group_col: str, value_col: str) -> Optional[Dict[str, Any]]:
    """单因素 ANOVA（F、p）。scipy 缺失时返回 None。"""
    try:
        from scipy import stats as _st
    except ImportError:
        return None
    groups = [g[value_col].dropna().values.astype(float) for _, g in df.groupby(group_col)]
    if len(groups) < 2:
        return None
    F, p = _st.f_oneway(*groups)
    return {"F": float(F), "p": float(p), "n_groups": len(groups)}


def pairwise_tests(df: pd.DataFrame, group_col: str, value_col: str,
                   correction: str = "bonferroni") -> Optional[List[Dict[str, Any]]]:
    """两两 Welch t 检验 + Bonferroni 校正；返回列表，元素含 pair/t/p/p_adj/n1/n2。"""
    try:
        from scipy import stats as _st
    except ImportError:
        return None
    groups = [(str(n), g[value_col].dropna().values.astype(float))
              for n, g in df.groupby(group_col)]
    m = len(groups)
    n_comparisons = m * (m - 1) // 2
    out = []
    for i in range(m):
        for j in range(i + 1, m):
            a, b = groups[i][1], groups[j][1]
            if len(a) < 2 or len(b) < 2:
                continue
            t, p = _st.ttest_ind(a, b, equal_var=False)
            out.append({"pair": f"{groups[i][0]} vs {groups[j][0]}",
                        "t": float(t), "p": float(p),
                        "p_adj": float(min(1.0, p * n_comparisons)) if correction == "bonferroni" else float(p),
                        "n1": int(len(a)), "n2": int(len(b))})
    return out


def significance_stars(p: Optional[float]) -> str:
    """p 值 → 星号标注。"""
    if p is None or (isinstance(p, float) and p != p):  # NaN
        return "n.s."
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "n.s."


# ----------------------------------------------------------------------------
# 11. 图件配方（一个调用 = 一张正确、可投稿的图）
# ----------------------------------------------------------------------------


def plot_correlation_heatmap(corr: pd.DataFrame, pval: Optional[pd.DataFrame] = None,
                             outdir: str = ".", stem: str = "corr_heatmap",
                             cmap: str = "RdBu_r", cols: float = 2) -> List[str]:
    """相关矩阵热图：格子内标注 r，p<0.05 加星号，色标范围 [-1,1]。"""
    fig, ax = plt.subplots(figsize=figure_size(cols, ratio=1.0))
    im = ax.imshow(corr.values.astype(float), cmap=cmap, vmin=-1.0, vmax=1.0)
    n = len(corr.columns)
    ax.set_xticks(range(n))
    ax.set_xticklabels([str(c) for c in corr.columns], rotation=45, ha="right", fontsize=6)
    ax.set_yticks(range(n))
    ax.set_yticklabels([str(c) for c in corr.columns], fontsize=6)
    for i in range(n):
        for j in range(n):
            v = float(corr.values[i, j])
            lab = f"{v:.2f}"
            if pval is not None:
                pv = float(pval.values[i, j])
                if pv < 0.05:
                    lab += significance_stars(pv)
            ax.text(j, i, lab, ha="center", va="center", fontsize=5.5)
    cbar = fig.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("r", fontsize=6.5)
    ax.set_title("Correlation matrix (* p<0.05, ** p<0.01, *** p<0.001)", fontsize=7)
    paths = export_figure(fig, stem, formats=("pdf", "svg", "png"), dpi=300, outdir=outdir)
    plt.close(fig)
    return paths


def plot_scatter_regression(df: pd.DataFrame, x_col: str, y_col: str,
                            outdir: str = ".", stem: str = "scatter_regression",
                            cols: float = 1, x_unit: str = "", y_unit: str = "") -> List[str]:
    """散点 + 最小二乘回归线 + Pearson r/p 标注。"""
    from scipy import stats as _st
    m = pd.concat([df[x_col], df[y_col]], axis=1).dropna().astype(float)
    x, y = m[x_col].values, m[y_col].values
    r, p = _st.pearsonr(x, y)
    slope, intercept = np.polyfit(x, y, 1)
    fig, ax = new_figure(cols=cols, ratio=0.8)
    ax.scatter(x, y, s=8, alpha=0.6, edgecolors="none", color="#0072B2")
    xs = np.linspace(x.min(), x.max(), 100)
    ax.plot(xs, slope * xs + intercept, color="#D55E00", lw=1.0,
            label=f"y = {slope:.3f}x + {intercept:.3f}")
    ax.set_xlabel(f"{x_col}{(' (' + x_unit + ')') if x_unit else ''}")
    ax.set_ylabel(f"{y_col}{(' (' + y_unit + ')') if y_unit else ''}")
    ax.text(0.03, 0.97, f"r = {r:.3f}, p = {p:.3g} {significance_stars(p)}",
            transform=ax.transAxes, va="top", fontsize=7)
    ax.legend(fontsize=6.5)
    paths = export_figure(fig, stem, formats=("pdf", "svg", "png"), dpi=300, outdir=outdir)
    plt.close(fig)
    return paths


def plot_grouped_bar(summary: pd.DataFrame, outdir: str = ".", stem: str = "grouped_bar",
                     value_col: str = "mean", error_col: str = "error",
                     y_unit: str = "", error_semantics: str = "95%CI") -> List[str]:
    """分组条形图：基线从 0，带误差线，颜色 Okabe–Ito。"""
    fig, ax = new_figure(cols=1, ratio=0.75)
    cats = [str(c) for c in summary.index]
    colors = categorical_palette(len(cats))
    ax.bar(cats, summary[value_col].values, yerr=summary[error_col].values,
           capsize=3, color=colors, edgecolor="black", linewidth=0.6)
    ax.set_ylim(0, None)
    ax.set_ylabel(f"{value_col}{(' (' + y_unit + ')') if y_unit else ''}")
    ax.set_xlabel("Group")
    ax.set_title(f"Error bars: {error_semantics}", fontsize=7)
    paths = export_figure(fig, stem, formats=("pdf", "svg", "png"), dpi=300, outdir=outdir)
    plt.close(fig)
    return paths


def plot_grouped_boxplot(df: pd.DataFrame, group_col: str, value_col: str,
                         outdir: str = ".", stem: str = "grouped_boxplot",
                         y_unit: str = "") -> List[str]:
    """按组箱线图（展示分布 + 离群点）。"""
    fig, ax = new_figure(cols=1, ratio=0.75)
    groups = [g[value_col].dropna().values for _, g in df.groupby(group_col)]
    names = [str(n) for n, _ in df.groupby(group_col)]
    bp = ax.boxplot(groups, tick_labels=names, patch_artist=True,
                    medianprops=dict(color="black", lw=0.8))
    colors = categorical_palette(len(groups))
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c)
        patch.set_alpha(0.7)
    ax.set_xlabel(group_col)
    ax.set_ylabel(f"{value_col}{(' (' + y_unit + ')') if y_unit else ''}")
    paths = export_figure(fig, stem, formats=("pdf", "svg", "png"), dpi=300, outdir=outdir)
    plt.close(fig)
    return paths


def plot_pca_biplot(coords: pd.DataFrame, loadings: pd.DataFrame, labels: Optional[Any] = None,
                    explained: Optional[Any] = None, outdir: str = ".",
                    stem: str = "pca_biplot") -> List[str]:
    """标准化 PCA 双标图：样本点 + 载荷箭头；轴标带方差解释率。"""
    fig, ax = new_figure(cols=1, ratio=0.9)
    if labels is None:
        ax.scatter(coords.iloc[:, 0], coords.iloc[:, 1], s=8, alpha=0.6,
                   color="#0072B2", edgecolors="none")
    else:
        cats = pd.Series(list(labels)).astype(str)
        colors = categorical_palette(cats.nunique())
        for c, col in zip(sorted(cats.unique()), colors):
            mask = cats.values == c
            ax.scatter(coords.iloc[:, 0].values[mask], coords.iloc[:, 1].values[mask],
                       s=8, alpha=0.6, color=col, edgecolors="none", label=str(c))
        ax.legend(fontsize=6.5)
    xl, yl = f"PC1", f"PC2"
    if explained is not None:
        xl += f" ({float(explained[0]) * 100:.1f}%)"
        yl += f" ({float(explained[1]) * 100:.1f}%)"
    ax.set_xlabel(xl)
    ax.set_ylabel(yl)
    # 载荷箭头
    scale = max(coords.iloc[:, 0].abs().max(), coords.iloc[:, 1].abs().max())
    for feat in loadings.index:
        ax.annotate("", xy=(loadings.loc[feat, "PC1"] * scale, loadings.loc[feat, "PC2"] * scale),
                    xytext=(0, 0), arrowprops=dict(arrowstyle="->", color="gray", lw=0.6))
        ax.text(loadings.loc[feat, "PC1"] * scale * 1.1, loadings.loc[feat, "PC2"] * scale * 1.1,
                str(feat), fontsize=6, color="gray")
    ax.axhline(0, color="black", lw=0.5, alpha=0.3)
    ax.axvline(0, color="black", lw=0.5, alpha=0.3)
    paths = export_figure(fig, stem, formats=("pdf", "svg", "png"), dpi=300, outdir=outdir)
    plt.close(fig)
    return paths


if __name__ == "__main__":
    # 最小自检：构造一份示例数据，跑通主要函数（不写文件到工作区外）
    demo = pd.DataFrame({
        "group": ["A"] * 30 + ["B"] * 30,
        "value": np.r_[np.random.RandomState(0).normal(10, 2, 30),
                       np.random.RandomState(1).normal(13, 3, 30)],
    })
    rep = audit(demo)
    print(audit_markdown(rep))
    print("chart:", chart_choice("categorical", "continuous", "comparison", n_categories=2))
    print("palette:", categorical_palette(3))
    print("grayscale check:", grayscale_check(categorical_palette(3)))
    print("error_bar(se):", error_bar(demo["value"].std(), len(demo), "se"))
    print("version:", version_string())
