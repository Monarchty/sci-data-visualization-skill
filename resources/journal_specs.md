# 目标期刊/报告导出规格参考

不同目标对格式、分辨率、栏宽、字号要求不同。导出前先确认目标，再从下表取规格；找不到目标时按「通用」列。

| 项目 | 通用（默认） | Nature 系 | Science 系 | Elsevier 系 | 学位论文/报告 |
|-|-|-|-|-|-|
| 单栏宽 | 3.5 in (89 mm) | 89 mm | 3.5 in | 90 mm | A4 版心宽 |
| 双栏宽 | 7.0 in (183 mm) | 183 mm | 7.0 in | 190 mm | 版心宽 |
| 1.5 栏宽 | 5.5 in (140 mm) | 120 mm | — | 140 mm | — |
| 最小字号 | 6 pt（下限 5 pt） | 5 pt（正文） | 6 pt | 6 pt | 10.5 pt |
| 位图分辨率 | 300 dpi | 300 dpi | 300 dpi | 300 dpi | 300 dpi |
| 线图分辨率 | 600 dpi | 600 dpi | 600 dpi | 600 dpi | 600 dpi |
| 矢量格式 | PDF / SVG / EPS | PDF / EPS | PDF / EPS | PDF / EPS / TIFF | PDF / SVG |
| 字体嵌入 | 必须嵌入 | 必须嵌入 | 必须嵌入 | 必须嵌入 | 建议嵌入 |
| 允许颜色 | 彩色或灰度均可 | 彩色或灰度 | 彩色或灰度 | 彩色或灰度 | 彩色或灰度 |

## 通用规则

1. **矢量优先**：PDF / SVG / EPS 可无损缩放，是投稿首选；同时给 PNG@300 dpi 供预览。
2. **字体嵌入**：`pdf.fonttype=42`、`ps.fonttype=42`、`svg.fonttype=none`（已写入 `style.mplstyle`）。未嵌入字体的 PDF 会被多数期刊系统退回。
3. **最小线宽**：导出后任何线条不得 < 0.25 pt；缩放到单栏后不得 < 0.25 pt。
4. **灰度/色盲**：无论是否彩色投稿，都要保证灰度打印与红绿色盲下相邻系列可区分（见 `vislib.grayscale_check` / `vislib.cvd_simulate`）。
5. **中文**：使用 Noto Sans CJK / Source Han Sans 等可嵌入字体；若环境无中文字体，用英文标签 + 图注中文说明，不得输出乱码。
6. **留白**：`bbox_inches="tight"` 收紧四周留白，但保留坐标轴标签不被裁切。

## 尺寸换算（inches ↔ mm）

- 1 in = 25.4 mm。
- 89 mm ≈ 3.5 in；120 mm ≈ 4.72 in；140 mm ≈ 5.5 in；183 mm ≈ 7.2 in；190 mm ≈ 7.48 in。
- `vislib.figure_size(cols, ratio)` 已封装常用栏宽。
