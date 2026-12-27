---
name: scientific-visualization
description: Produce reproducible, publication-grade figures from research and tabular data. Use whenever a task asks to read a data dictionary, clean data, run statistics, and create charts or figures (distributions, comparisons, correlations, trends, compositions, multivariate views) together with captions and re-runnable code. Covers chart selection by data type and analysis goal, visual encoding, annotation, colorblind- and grayscale-safe styling, and journal-ready export with embedded fonts and 300-dpi rasters.
---

# 科研数据可视化 Skill

本 Skill 把「原始数据表」变成「可直接进入投稿或正式报告的图件」，并保证从数据到成图的全过程可被他人复跑、逐元素核对。它是一套可执行的规则 + 可复用的 Python 工具，不是「建议用柱状图」的泛泛文字。

## 何时使用

当任务要求对科研/表格数据做**清洗 → 统计 → 可视化 → 导出**，且最终交付物必须包含**真实图件、绘图代码、图注、数据口径记录**时使用。典型输入：案例数据文件（CSV/TSV/Excel/SQLite/JSON）、数据字典、字段语义、分析问题；典型输出：清洗后数据、统计结果、图件（PDF/SVG + 300 dpi PNG）、图注、`result.json`、可重跑代码与日志。

**不负责**：实验设计、统计方法创新、论文正文写作、图像后期美化。**适用边界**：以表格数据（连续/分类/时间/多变量/分组）为主；图像数据、地图、网络图不在本 Skill 核心范围内，如遇到应明确标注为不适用并给出理由。

## 运行环境契约

评测时 Skill 安装在 `/skills/weekly-skill/`，Agent 在 `/app/work/` 工作。按以下路径读写：

- 输入事实来源：`/input/case.json`、`/input/task.md`，以及它们引用的材料（数据文件、SQLite 数据库、原论文 PDF）。**以实际文件内容为准**，不得依据文件名或领域标签补造数据；PDF 用 `pdftotext` 解析原始 PDF，不用预提取的答案层。
- 工作目录：`/app/work/`（脚本、中间文件放这里）。
- 最终交付：`/app/output/`（图件、代码副本、`result.json`、清洗日志、口径表等）。
- 若案例自带 `output_contract`，其每个字段都必须原样出现在 `result.json` 中；`result.json` 必须含 `case_id`。
- 资源（脚本/样式/规范）在 `/skills/weekly-skill/` 下与 `SKILL.md` 同级，用相对路径引用；首次使用前把 `scripts/vislib.py` 复制到 `/app/work/`。

## 总流程（按顺序执行，勿跳步）

0. 盘点输入：读 `case.json`/`task.md` → 定位数据文件与数据字典 → 记录字段语义、单位、约束、样本量口径。
1. 数据口径审计与清洗（缺什么、异常什么、重复多少、类型是否正确）。
2. 统计假设判断（正态性、方差齐性、样本量）→ 决定误差线口径与显著性检验。
3. 图表选择（按数据类型 × 分析目的查决策表）。
4. 视觉编码（位置/长度/角度/面积/颜色/形状/分面）与反模式规避。
5. 标注与图注（轴标目+单位、图例、误差线定义、显著性标记、n 与方法）。
6. 可读性（字号、网格、色盲友好、灰度可辨、面板编号、单栏缩放）。
7. 发表级导出（矢量 + 300 dpi，字体嵌入，中文，栏宽，线宽下限）。
8. 复现与交付（代码 + 数据快照 + 清洗规则 + 逐元素来源核对 + `result.json`）。

每一步的「做了什么、为什么、改变了什么」都要写进日志（`/app/output/work_log.md`），否则过程不可复核。任何一步失败或无法解释，都要在日志和 `result.json` 中**明确说明**，不得静默掩盖。

---

## 第 1 步：数据口径审计与清洗

1. **先读数据字典**：列名、中文含义、单位、取值域、约束（如「年龄 1–365 天」「强度单位 MPa」）。字典与数据冲突时以字典为准并在日志注明。
2. **读入**：用 `vislib.read_any(path)`（自动处理 CSV/TSV/Excel/SQLite/JSON 与 UTF-8/GBK 编码）。SQLite 先 `sqlite3` 列出表名与 schema，再按需查询，记录查询语句。
3. **审计（只读，不改数据）**：用 `vislib.audit(df)` 输出——
   - 每列类型、缺失数、唯一值数、重复行数；
   - 数值列用 IQR 标出疑似离群点（`Q1-1.5·IQR`、`Q3+1.5·IQR` 之外），**只标不删**；
   - 分类列类别数与各类频次。
4. **清洗必须显式、可逆、留痕**：用 `vislib.clean(df, rules)`，每条规则形如 `(列, 动作, 理由)`。动作限定：`drop_missing` / `impute_median` / `impute_mean` / `impute_mode` / `clip_winsor` / `drop_duplicates` / `cast` / `drop_row`。**禁止**无记录的隐式删除。清洗后写 `/app/output/cleaning_log.md`：每列「处理前数量 → 处理后数量 + 方法 + 理由」。
5. 对缺失/异常/重复的结论三选一明确写清：**删除**（含理由与数量）、**填补**（含方法）、**保留并标注**（含原因）。小样本（n < 30）慎用删除；离群点如属真实测量，优先保留并在图注说明。

## 第 2 步：统计假设与误差线

1. **正态性**：用 `vislib.normality_test(series)`（Shapiro-Wilk，n ≤ 5000，报告 W、p 与 `normal` 布尔）；大样本辅以直方图/QQ 图目测。**不满足正态**或 n 很小时：位置用中位数 + IQR，比较用非参数检验（Mann–Whitney U / Wilcoxon / Kruskal–Wallis）。
2. **方差齐性**：Levene 检验；方差不齐时注明并选用 Welch 校正——两两比较默认用 `vislib.pairwise_tests()`（内部即 Welch t 检验），不要用等方差 t 检验。
3. **组间比较**：≥3 组先做单因素 ANOVA（`vislib.anova()`），显著（p<0.05）再做两两比较（`vislib.pairwise_tests()`，Bonferroni 校正，报告 `p_adj`）。星号标注用 `vislib.significance_stars(p)`。
4. **误差线口径三选一并写进图注**，不得只写「±误差」：
   - **SD（标准差）**：描述样本**离散程度**；
   - **SE（标准误）= SD/√n**：描述**均值估计精度**；
   - **95% CI（置信区间）**：均值 ± t₀.₀₂₅·SE，描述**总体均值范围**。
   同一图内所有误差线口径必须一致。
5. **显著性标记**：两两比较或分组比较时用 `*`(p<0.05)、`**`(p<0.01)、`***`(p<0.001)，或直接标注 p 值；图注写明「多重比较是否校正（如 Bonferroni/FDR）」，未校正则如实说明。
6. **样本量**：图注写明每组的 `n`。

## 第 3 步：图表选择（决策表）

按「x 轴数据类型 × 分析目的」选择；不推荐项同样要能说出理由。

| 分析目的 \ 数据类型 | 连续 x | 分类 x（无序） | 分类 x（有序） | 时间/序列 x |
|-|-|-|-|-|
| 分布 | 直方图 / 核密度 / 箱线图（多组） | 柱状（每类频次） | 柱状（按顺序排） | 时间直方图 |
| 比较 | 散点 + 回归 | 条形图（**非饼图**） | 条形图（保持顺序） | 折线 + 误差带 |
| 相关 | 散点图 + Pearson/Spearman r | 箱线图分组 | — | 自相关/滞后图 |
| 趋势 | 散点 + 平滑线（注明方法） | — | 柱状趋势 | 折线图 |
| 构成 | 堆叠面积（**非饼图**） | 堆叠条形/100% 堆叠 | 堆叠条形 | 堆叠面积 |
| 多变量 | 散点矩阵 / 相关热图 / PCA 前两主成分 | 分组箱线/小提琴 | — | 平行坐标 |

**反模式（必须避免）**：
- 无序分类用**饼图**（角度/面积比较不精确）→ 改用条形图；确有构成需求才用堆叠条形，且 ≤ 5 类。
- 时间序列画成**并列柱**（时间顺序被破坏）→ 用折线。
- 连续变量强行分箱后画柱状（信息丢失）→ 保留连续编码。
- 类别过多（> 12 类）硬塞一张图 → 合并小类为「其他」、或用水平条形按值排序、或分面。
- 双轴图滥用 → 仅当两个量纲不同的变量共享同一趋势且必须并列时才用，并给两个轴都标单位与刻度范围，避免视觉误导。

### 按数据画像快速定策略（通用方法论，非预制答案）

先给数据「画像」，再定图件，避免用错图型。三类常见形态：

| 数据形态 | 分析目的 | 优先图件 | 必备统计 | 高频错误 |
|-|-|-|-|-|
| 多连续特征 + 连续目标（工程/材料回归数据） | 找哪些输入与目标相关 | 相关热图（r + p，见 `correlation_matrix`）、散点矩阵、关键自变量 vs 目标散点 + 回归线 | Pearson/Spearman r 与 p、各列单位 | 把 8+ 个特征硬塞饼/柱图；只画相关热图不报 p 值 |
| 少特征多类（4 个连续特征 + 3 类） | 展示类别可分性 | 两两特征散点（颜色 + 形状编码类别）、分组箱线/小提琴、均值 ± SE 条形 | 每组 n/均值/标准差、ANOVA 或成对比较 | 只靠颜色区分类别（色盲不可分）；不标每组 n |
| 多维化学/谱学特征（13 特征 + 3 类，量纲差异大） | 高维特征降维可视化 | 标准化后 PCA 前两主成分散点（`pca_coords`）、按类分组特征箱线、相关热图 | 标准化 PCA 方差解释率、组间差异 | 未标准化就 PCA；量纲差异大仍放同一线性轴 |

**规则**：先 `audit` 判明每列是连续/分类/时间；连续目标 + 连续特征优先「散点 + 回归 + r/p」；多类比较优先「位置/长度编码 + 误差线」；量纲差异大的多维数据先标准化再降维。所有统计量必须来自实际计算并写进图注与 `result.json`，不凭印象填写。

### 图件配方（直接调用，不要手写绘图代码）

`vislib` 已内置 5 个「一个调用 = 一张正确图」的配方，全部含基线从 0、误差线、Okabe–Ito 色盲配色、显著性星号、英文图内标签（避免缺中文字体时乱码）、PDF/SVG+300dpi 导出：

| 场景 | 调用 | 说明 |
|-|-|-|
| 相关矩阵 | `plot_correlation_heatmap(corr, pval, outdir, stem)` | 格子内标 r，p<0.05 加星号，色标 [-1,1] |
| 散点 + 回归 | `plot_scatter_regression(df, x, y, outdir, stem, x_unit=..., y_unit=...)` | 标 Pearson r/p 与回归方程 |
| 分组条形 | `plot_grouped_bar(group_summary_df, outdir, stem, y_unit=..., error_semantics="95%CI")` | 基线 0 + 误差线 |
| 分组箱线 | `plot_grouped_boxplot(df, group_col, value_col, outdir, stem, y_unit=...)` | 分布 + 离群点 |
| PCA 双标图 | `plot_pca_biplot(coords, loadings, labels, explained, outdir, stem)` | 轴标带方差解释率 + 载荷箭头 |
| 成对散点矩阵 | `pd.plotting.scatter_matrix(df, alpha=0.5, figsize=(8,8))` | 多特征两两散点（pandas 内置） |

调用后把返回的文件路径填入 `result.json` 的 `figures`；中文说明放进 `build_caption()` 生成的图注（文本，不受字体影响）。

## 第 4 步：视觉编码

1. **映射优先级**：位置 > 长度 > 斜率/角度 > 面积 > 颜色/明度 > 形状。能用位置/长度表达的差异，不用面积或角度（避免夸大）。
2. **连续变量**：位置、长度、颜色（顺序色图）；**有序数据用顺序色图，无序分类用定性色图，不发散数据不用发散色图**。
3. **分类**：颜色 + 形状；色盲友好定性色板用 Okabe–Ito（见 `scripts/vislib.py` 的 `okabe_ito()`），**颜色与形状同时编码**，避免只靠颜色。
4. **坐标轴**：
   - 基线从 0 开始（条形图**必须**从 0）；如需截断，用明确的「//」断开符号并在图注说明；
   - 对数轴必须标注「log10(x)」或「对数刻度」，不得把对数轴当线性轴读；
   - 量纲差异大的多序列，优先分面或归一化，而非双轴。
5. **量纲与单位**：所有数值轴带单位；无量纲量写明「无量纲」或比值。
6. **分面**：维度超过 3 个时用 `facet` 分面，面板按逻辑顺序排列并标面板号（a/b/c…）。

## 第 5 步：标注与图注

1. **坐标轴标目**：`变量名（单位）`；轴刻度数字保留合理有效数字。
2. **图例**：每个系列名与源数据列/分组一一对应；图例放在不遮挡数据处，或图外。
3. **误差线**：写清 SD / SE / 95% CI（见第 2 步）。
4. **显著性**：星号或 p 值 + 是否多重比较校正。
5. **色标**：颜色映射连续变量时，色标条必须带**数值范围与单位**。
6. **面板编号**：多面板图每个面板标 `a`、`b`、`c`…，按阅读顺序。
7. **比例尺/关键刻度**：涉及几何尺度（地图、显微镜图）时给比例尺。
8. **图注必须独立自足**：读者不读正文也能懂。模板见 `resources/caption_template.md`，自动拼装函数见 `vislib.build_caption()`。

## 第 6 步：可读性

- 字号：正文图**不小于 6 pt**（绝对下限 5 pt）；轴标签、图例、刻度同档。
- 网格：浅灰、放在数据之下，不喧宾夺主；无信息网格去掉。
- 配色：默认 Okabe–Ito / viridis；**必须做灰度与色盲检查**（`vislib.grayscale_luminance()` 报告相邻系列明度差，`vislib.cvd_simulate()` 模拟红绿/蓝黄色盲后重新核对可区分性）。
- 缩放：成品缩到**单栏宽度（约 3.5 in / 89 mm）**后元素仍可读；多面板图用双栏（约 7 in / 183 mm）。
- 中文与特殊符号：字体用支持中文的字体（如 Noto Sans CJK / Source Han Sans），导出前确认无乱码。

## 第 7 步：发表级导出

1. **格式**：主交付为 **PDF 或 SVG（矢量，字体已嵌入）**，同时输出 **PNG @ 300 dpi**（线图可用 600 dpi）供预览。
2. **尺寸**：按目标期刊栏宽——单栏 3.5 in / 89 mm，双栏 7 in / 183 mm，1.5 栏 5.5 in / 140 mm（具体见 `resources/journal_specs.md`）。
3. **字体嵌入**：matplotlib 用 `pdf.fonttype=42`、`ps.fonttype=42`、`svg.fonttype=none`（见 `resources/style.mplstyle`）。
4. **线宽与字号下限**：导出后不放大缩小导致线条 < 0.25 pt 或字号 < 5 pt。
5. **中文**：无中文字体时，可用英文标签并在图注给中文对应；**不得**输出豆腐块乱码。
6. 统一调用 `vislib.export_figure(fig, stem, formats=("pdf","svg","png"), dpi=300)`。

## 第 8 步：复现与交付

1. **代码**：单文件 `plot_*.py`，从头可重跑（含数据读取、清洗、统计、绘图、导出），脚本头部注释写明依赖与版本。
2. **数据快照**：把清洗后的数据存为 `cleaned_*.csv`，并附 `cleaning_log.md` 记录原始→清洗的每一处改动。
3. **逐元素来源表**：`provenance.md` 列出「图上的每个关键元素 ← 对应源数据值/统计量/规则」，例如「图 1 系列 A 均值 12.3 ← `df.groupby('grp')['x'].mean()`」。
4. **一致性校验**：交付前运行 `vislib.verify_consistency()`，核对图中记录的数值与源数据一致；不一致即修正。
5. **版本与日志**：记录 Python/pandas/matplotlib 版本、随机种子、运行时间到 `work_log.md`。
6. **`result.json`**：见下节 schema。

## result.json 输出契约

`/app/output/result.json` 必须包含（并合并案例自带的 `output_contract` 全部字段）：

```json
{
  "case_id": "<来自 case.json>",
  "status": "success | partial | failed",
  "data_summary": {"n_rows": 0, "n_cols": 0, "columns": [], "missing": {}, "duplicates": 0},
  "cleaning": {"rules": [], "log_file": "cleaning_log.md", "unresolved": []},
  "statistics": {"tests": [], "error_bar_semantics": "SD|SE|95%CI", "notes": ""},
  "figures": [{"path": "fig1_strength_vs_age.pdf", "png": "fig1_strength_vs_age.png", "caption": "...", "provenance": "provenance.md#fig1"}],
  "code": ["plot_fig1.py"],
  "quality": {"provenance_file": "provenance.md", "work_log": "work_log.md", "consistency_checked": true},
  "anomalies": [{"kind": "missing|outlier|query_failed|unexplained|manual", "detail": "", "handled": ""}],
  "uncertainty": "",
  "sources": [],
  "change_log": []
}
```

**关键（避免被判 partial）**：案例 `task.md` / `case.json` 里若提供了 `output_contract`（或 verifier 要求的字段清单），必须**逐字复制其全部字段名**到 `result.json` 顶层，与上述字段合并；能填的填真实值，填不了的值填 `null` 或 `"unknown"` 并在 `anomalies` 说明原因。**绝不能省略字段名**——缺一个必填字段就会判不完整。`case_id` 必须取自 `case.json`，不得自造。

**用代码保证不丢字段**：第一步用 `vislib.load_case("/input/case.json")` 读取 `case_id`、`data_path`、`required_fields`；最后用 `vislib.save_result(result, "/app/output", required_fields=case["required_fields"], case_id=case["case_id"])` 写盘——它会自动把缺失的必需字段填 `null` 并记入 `anomalies`，从机制上杜绝「漏字段」。

`partial` 时必须写清缺失的部分与原因；`failed` 时必须写清失败步骤与证据。**不得**伪造缺失的软件状态或科学数据。

### 每个案例 /app/output 的最小交付清单

缺一不可，按此核对后再退出：

1. `result.json` —— 含 `case_id` + 全部 `output_contract` 字段 + 标准字段（用 `save_result` 生成）。
2. `plot_*.py` —— 从零可重跑的绘图脚本（含数据读取、清洗、统计、绘图、导出）。
3. `fig_*.pdf` + `fig_*.png`（300 dpi）—— 实际图件。
4. `cleaning_log.md` —— 每处数据改动留痕。
5. `provenance.md` —— 图上每个关键数值 ↔ 源数据/统计量逐项对应。
6. `work_log.md` —— 版本、随机种子、运行时间、失败与异常说明。

## 异常处理（识别 → 处置 → 说明）

| 情况 | 处置 |
|-|-|
| 缺失值 | 见第 1 步；按列记录方法，不静默删除 |
| 离群值 | 标出 + 保留或 winsorize，图注说明 |
| 重复记录 | 判定真重复（完全同值）还是合法重复；真重复去重并记录数量 |
| 样本量不足（n<30 或组内 n<5） | 用非参数检验，图注说明小样本局限 |
| 类别过多（>12） | 合并/排序/分面，不在单图硬塞 |
| 字段类型混杂 | 显式 `cast` 并记录；无法转换的列为异常 |
| 中文列名/中文数据 | 用 UTF-8/GBK 兼容读取，导出确认无乱码 |
| 日期时间列 | 转 `datetime`，排序后画时间序列，轴用日期刻度 |
| 查询失败（SQL） | 记录 SQL 与错误，改用手工表或明确标注失败 |
| 导出失败（字体/权限/磁盘） | 降级为 PNG@150 dpi 并标注「非最终版」，或报告缺字体 |
| 无法解释的结果 | 明确写「无法解释」，不强行归因 |

## 数据形态鲁棒性

- **宽表 vs 长表**：绘图前用 `pandas.melt` 转长表（分组绘图必需）；保留原始宽表快照。
- **缺失列**：按数据字典核对该有的列，缺失即报，不假设补 0。
- **混合类型**：先 `audit` 分型，再对每列定编码。
- **数值极端范围**：跨度 > 3 个数量级时考虑对数轴并明示，或对特定列归一化后注明。

## 交付前自检清单（全部通过才导出）

1. 每个数值轴有**标目 + 单位**。
2. 条形图基线从 0；对数轴已标注。
3. 图例每个系列与源数据列/分组一一对应。
4. 误差线写明 SD/SE/CI，且全图一致。
5. 显著性星号有对应 p 值或检验说明。
6. 连续色标带数值范围与单位。
7. 多面板有 a/b/c 编号并按顺序。
8. 灰度与色盲检查通过（相邻系列可区分）。
9. 图注独立可读（含 n、方法、单位、误差线定义）。
10. 导出 PDF/SVG 字体已嵌入 + PNG@300 dpi；缩到单栏仍可读。
11. 每个图上关键数值能回溯到源数据（provenance 表齐全）。
12. 代码从零可重跑，版本与随机种子已记录。

## 资源索引（与 SKILL.md 同级）

- `scripts/vislib.py`：清洗/审计/选图/配色/导出/图注/一致性校验的可复用函数。
- `resources/style.mplstyle`：matplotlib 全局样式（字号、网格、SVG 字体嵌入）。
- `resources/journal_specs.md`：期刊栏宽、dpi、格式、字号下限。
- `resources/caption_template.md`：图注模板与填空字段。
- `resources/checklist.md`：可打印的交付前自检清单。
- `resources/data_dict_template.md`：数据字典模板（供 Agent 从案例字典整理）。
- `examples/minimal_example.md`：最小调用示例（**示意输出，非正式案例答案**）。
- `examples/full_walkthrough.md`：端到端完整走查（`load_case` → 审计清洗 → 统计 → 绘图 → 一致性校验 → `save_result`），可整段照用。

## 禁止事项

- 不提交预先写好的案例答案，不以「图应该长这样」的文字替代真实运行。
- 不伪造数据、不编造统计量、不把对数轴当线性轴、不给无单位的轴。
- 不静默删除/填补数据；一切改动留痕。
- 不在提交文件中写入账号凭证或 API Key。
