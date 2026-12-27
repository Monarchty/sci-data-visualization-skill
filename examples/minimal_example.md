# 最小调用示例

> 以下为**示意输出**，用于说明接口与完整流程；不是正式案例结果，不冒充测评答案。

## 输入（示意）

`/input/case.json`：

```json
{
  "case_id": "demo-001",
  "data": "/input/demo.csv",
  "task": "比较 A、B 两组的连续指标，并给出均值、误差线与统计显著性。"
}
```

`/input/demo.csv`（示意，仅 6 行）：

```csv
group,value
A,10.2
A,11.0
A,9.8
B,13.1
B,12.4
B,13.8
```

## 调用（示意）

```python
# /app/work/plot_demo.py
import vislib
import pandas as pd
import matplotlib.pyplot as plt

vislib.apply_style()
df = vislib.read_any("/input/demo.csv")

# 1) 审计
rep = vislib.audit(df)
open("/app/output/audit.md", "w", encoding="utf-8").write(vislib.audit_markdown(rep))

# 2) 清洗（本示例无缺失/重复，故规则为空）
cleaned, clog = vislib.clean(df, [])
open("/app/output/cleaning_log.md", "w", encoding="utf-8").write(vislib.cleaning_log_markdown(clog))

# 3) 统计：均值、标准差、SE、t 检验
g = cleaned.groupby("group")["value"]
summary = g.agg(["mean", "std", "count"])
se = summary["std"] / (summary["count"] ** 0.5)
from scipy import stats
t, p = stats.ttest_ind(cleaned[cleaned.group == "A"]["value"],
                       cleaned[cleaned.group == "B"]["value"])

# 4) 绘图：条形图（分类比较），基线从 0
fig, ax = vislib.new_figure(cols=1, ratio=0.75)
colors = vislib.categorical_palette(2)
ax.bar(summary.index, summary["mean"], yerr=se, capsize=3,
       color=colors, edgecolor="black", linewidth=0.6)
ax.set_ylim(0, None)                      # 基线从 0
ax.set_xlabel("分组")
ax.set_ylabel("指标值（单位）")
# 显著性
ax.annotate(f"p = {p:.3f}", xy=(0, summary['mean'].max() + se.max() * 1.2),
            ha="center", fontsize=6.5)

# 5) 导出：矢量 + 300 dpi
vislib.export_figure(fig, "fig_demo", formats=("pdf", "svg", "png"),
                     dpi=300, outdir="/app/output")

# 6) 一致性校验：图上均值必须等于源数据均值
issues = vislib.verify_consistency(
    {"mean_A": summary.loc["A", "mean"], "mean_B": summary.loc["B", "mean"]},
    pd.concat([cleaned[cleaned.group == "A"]["value"],
               cleaned[cleaned.group == "B"]["value"]]))
assert not issues, issues
```

## 示意输出（节选）

- `/app/output/fig_demo.pdf`（矢量，字体嵌入）、`fig_demo.png`（300 dpi）
- `/app/output/cleaning_log.md`（本示例无改动）
- `/app/output/result.json`：

```json
{
  "case_id": "demo-001",
  "status": "success",
  "statistics": {
    "tests": [{"name": "t-test", "t": 7.45, "p": 0.0017}],
    "error_bar_semantics": "SE",
    "notes": "n=3/组，小样本；此处仅示意"
  },
  "figures": [{"path": "fig_demo.pdf", "png": "fig_demo.png",
               "caption": "图 1. B 组均值高于 A 组。误差线为 SE。n=3/组。"}],
  "anomalies": []
}
```

## 说明

- 真实案例中必须按数据字典补全单位、误差线口径、样本量、多重比较校正。
- 小样本（n=3）时应改用非参数检验或明确标注局限，此处为接口示意故用 t 检验。
