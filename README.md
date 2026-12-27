# scientific-visualization Skill：使用与方法说明

## 这是什么

一个可被 Agent 调用的「科研数据可视化」Skill：把原始数据表变成可直接投稿/进入正式报告的图件，并保证从数据到成图的每一步可复核、可重跑。它同时交付**图件、绘图代码、图注、数据口径记录**，而不是一段「建议使用柱状图」的文字。

## 解决什么问题

现有 Agent 画图的典型失败是：图表类型与数据不匹配、坐标轴处理不当（截断基线/对数轴当线性轴）、编码不可读（饼图滥用、配色灰度/色盲不可辨）、标注缺失（无单位、误差线不写清 SD/SE/CI）、导出不可用（分辨率不足、字体未嵌入、中文乱码、栏宽不符）、过程不可复核。本 Skill 把「图表选择、视觉编码、标注图注、可读性、发表级导出、复现留痕」固化为规则与可复用代码，让 Agent 每一步都有依据。

## 目录结构

```
SKILL.md                       # 核心规则（先读这个）
README.md                      # 本说明
SUBMISSION.md                  # 作品说明（好任务/好作品/好效果）
scripts/vislib.py              # 可复用 Python 工具库
resources/style.mplstyle       # matplotlib 全局样式
resources/journal_specs.md     # 期刊栏宽/dpi/格式/字号
resources/caption_template.md  # 图注模板
resources/checklist.md         # 交付前自检清单
resources/data_dict_template.md# 数据字典模板
examples/minimal_example.md    # 最小调用示例（示意）
examples/full_walkthrough.md   # 端到端完整走查（load_case → save_result）
```

## 依赖与安装

- Python ≥ 3.9；`numpy`、`pandas`、`matplotlib`；统计检验时需 `scipy`。
- 安装：`pip install numpy pandas matplotlib scipy`。
- 中文图件建议安装可嵌入字体（Noto Sans CJK / Source Han Sans），并设 `matplotlib.rcParams["font.sans-serif"]`；无字体时用英文标签 + 图注中文说明。

## 调用方式（Agent 侧）

1. 把 `scripts/vislib.py` 复制到工作目录（如 `/app/work/`）。
2. 在绘图脚本中 `import vislib`，应用样式：`vislib.apply_style()`。
3. 按 `SKILL.md` 的 8 步流程执行：读数据 → 审计 → 清洗 → 统计 → 选图 → 编码 → 标注 → 导出 → 复现交付。
4. 交付物写入 `/app/output/`（图件、代码、`result.json`、`cleaning_log.md`、`provenance.md`、`work_log.md`）。

最小调用见 `examples/minimal_example.md`。

## 输入输出

- **输入**：案例数据文件（CSV/TSV/Excel/SQLite/JSON）、数据字典、字段语义、分析问题（`/input/case.json` + `/input/task.md`）。
- **输出**：
  - 图件：PDF/SVG（矢量，字体嵌入）+ PNG（300 dpi）；
  - 代码：`plot_*.py`（从头可重跑）；
  - 数据：`cleaned_*.csv` + `cleaning_log.md`；
  - 复现：`provenance.md`（图元素 ↔ 源数据逐项核对）+ `work_log.md`（版本/种子/时间）；
  - 结构化结果：`result.json`（含 `case_id` 与案例全部 `output_contract` 字段）。

## 关键方法（对应评分维度）

- **图表选择决策表**：按「数据类型 × 分析目的」给出推荐图型与不推荐理由（SKILL.md 第 3 步）。
- **视觉编码规则**：位置 > 长度 > 角度 > 面积；条形从 0；对数轴标注；类别过多合并/排序/分面。
- **误差线语义**：SD（离散）/ SE（均值精度）/ 95% CI（总体均值范围）三选一、全图一致、写进图注。
- **色盲 + 灰度可辨**：Okabe–Ito 定性色板 + `grayscale_check` + `cvd_simulate`。
- **发表级导出规格**：期刊栏宽（89/140/183 mm）、300/600 dpi、字体嵌入、字号下限。
- **数据画像 → 图策略**：按数据形态（多连续回归 / 少特征多类 / 高维化学特征）快速定位图件与必备统计。
- **统计辅助**：`correlation_matrix`（r + p）、`pca_coords`（标准化 PCA + 方差解释率）、`group_summary`（n/mean/sd/se/ci）直接可用。
- **图件配方**：`plot_correlation_heatmap` / `plot_scatter_regression` / `plot_grouped_bar` / `plot_grouped_boxplot` / `plot_pca_biplot` —— 一个调用得到一张基线从 0、带误差线、色盲配色、显著性星号、英文标签、300dpi 的可投稿图。
- **一致性校验**：`verify_consistency` 把图上关键数值回溯到源数据，杜绝「图漂亮但数值对不上」。

## 适用范围与限制

- **适用**：以表格数据为主的科研图（分布、比较、相关、趋势、构成、多变量）。
- **不适用**：图像/遥感数据、地图、网络图、实验设计、统计方法创新、论文正文与后期美化；遇到时明确标注并说明理由。
- **小样本**（n<30）：自动切换中位数/IQR 与非参数检验，并在图注说明局限。
- **类别过多/量纲差异大**：合并、排序、分面或归一化，不硬塞单图。

## 失败处理

- 缺列、类型混杂、编码失败 → `read_any`/`audit` 报告，不假设补 0。
- 字体缺失 → 降级英文标签 + 图注中文说明，或报告缺字体。
- 导出失败（权限/磁盘/字体）→ 降级 PNG@150 dpi 并标注「非最终版」，或报告原因。
- 查询失败 → 记录 SQL 与错误，改用手工表或明确标注失败。
- 无法解释的结果 → 明确写「无法解释」，不强行归因。

## 自查方法

交付前逐项核对 `resources/checklist.md`（正确性 / 可读性 / 图注 / 导出 / 复现 / 异常披露六组）。任何一项不满足，先修再导出。
