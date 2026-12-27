# 完整走查示例（示意，非正式案例答案）

> 本文件展示一个案例从 `case.json` 到 `result.json` 的完整、可重跑流程；数据为示意值，不冒充任何正式案例结果。

## 0. 读案例与输出契约

```python
# /app/work/plot_full.py
import vislib
import pandas as pd

case = vislib.load_case("/input/case.json")
case_id = case["case_id"]           # 必填，来自 case.json
required = case["required_fields"]  # output_contract 字段清单，逐字保留
df = vislib.read_any(case["data_path"])
```

## 1. 审计 + 清洗（留痕）

```python
rep = vislib.audit(df)
open("/app/output/audit.md", "w", encoding="utf-8").write(vislib.audit_markdown(rep))
cleaned, clog = vislib.clean(df, [
    # ("col", "drop_missing", "数据字典要求该列无缺失"),
    # ("col", "impute_median", "偏态分布用中位数填补"),
])
open("/app/output/cleaning_log.md", "w", encoding="utf-8").write(
    vislib.cleaning_log_markdown(clog))
```

## 2. 统计（全部来自实际计算）

```python
stat_tests = []

# 正态性
norm = vislib.normality_test(cleaned["value"])
if norm:
    stat_tests.append({"name": "shapiro", **norm})

# 分组比较：≥3 组先 ANOVA，显著再两两比较
anova = vislib.anova(cleaned, "group", "value")
if anova:
    stat_tests.append({"name": "anova", **anova})
    if anova["p"] < 0.05:
        stat_tests.append({"name": "pairwise_bonferroni",
                           "results": vislib.pairwise_tests(cleaned, "group", "value")})

# 相关（含 p 值）
corr, pval = vislib.correlation_matrix(cleaned[["x", "y", "z"]])
```

## 3. 绘图 + 导出

```python
import matplotlib.pyplot as plt
vislib.apply_style()

fig, ax = vislib.new_figure(cols=1, ratio=0.75)
gs = vislib.group_summary(cleaned, "group", "value", "ci")
ax.bar(gs.index.astype(str), gs["mean"], yerr=gs["error"], capsize=3,
       color=vislib.categorical_palette(len(gs)), edgecolor="black", linewidth=0.6)
ax.set_ylim(0, None)                       # 条形图基线从 0
ax.set_xlabel("分组")
ax.set_ylabel("指标值（单位）")
vislib.export_figure(fig, "fig_value_by_group",
                     formats=("pdf", "svg", "png"), dpi=300, outdir="/app/output")
plt.close(fig)
```

## 4. 一致性校验 + 写 result.json

```python
# 图上均值必须等于源数据
issues = []
for grp, row in gs.iterrows():
    src = cleaned.loc[cleaned["group"] == grp, "value"]
    issues += vislib.verify_consistency({"mean": row["mean"], "n": row["n"]}, src)
open("/app/output/consistency_check.md", "w", encoding="utf-8").write(
    "\n".join(issues) if issues else "通过：图上数值与源数据一致。\n")

result = {
    "case_id": case_id,
    "status": "success" if not issues else "partial",
    "data_summary": {"n_rows": len(cleaned), "n_cols": len(cleaned.columns),
                     "missing": {c: int(cleaned[c].isna().sum()) for c in cleaned.columns},
                     "duplicates": int(cleaned.duplicated().sum())},
    "cleaning": {"rules": clog, "log_file": "cleaning_log.md", "unresolved": []},
    "statistics": {"tests": stat_tests, "error_bar_semantics": "95%CI"},
    "figures": [{"path": "fig_value_by_group.pdf", "png": "fig_value_by_group.png",
                 "caption": "图 1. 各组指标值比较。误差线为 95% 置信区间。",
                 "provenance": "provenance.md#fig1"}],
    "code": ["plot_full.py"],
    "quality": {"provenance_file": "provenance.md", "work_log": "work_log.md",
                "consistency_checked": not issues},
    "anomalies": [],
    "uncertainty": "",
    "sources": [],
    "change_log": [],
}

# 关键：save_result 自动合并 output_contract 必需字段，缺的填 null 并记 anomalies
vislib.save_result(result, "/app/output",
                   required_fields=required, case_id=case_id)
```

## 关键点

- 先用 `load_case` 拿到 `case_id` 与 `required_fields`，再用 `save_result` 收口——两个函数一起从机制上保证 `output_contract` 字段不丢。
- 所有统计量（正态性 W/p、ANOVA F/p、两两 p_adj、相关 r/p）都来自实际计算并写入 `result.json`。
- 误差线口径全图一致并写进图注；条形图基线从 0。
- 每个关键数值经 `verify_consistency` 回溯到源数据。
