# 评测记录

| 文件或目录 | 内容 |
|---|---|
| [model-scores.csv](model-scores.csv) | 24 份历史原卷的诊断分、严格 reward 和离线复评分。Q04、Q10 标为旧题面，另外 10 题的公开输入与发布版一致。 |
| [model-runs/](model-runs/) | 按题号和模型保存原始 Excel、Harbor 回执、轨迹、原评分回执及离线复评回执。 |
| [oracle/](oracle/) | 当前发布题集 12 题的 Harbor 回执和评分明细。 |
| [control-results.json](control-results.json) | 30 份正反对照的预期及实际结果。 |
| [task-manifest.json](task-manifest.json) | 发布题面、材料、参考表和评分器哈希。 |
| [rubric-notes.json](rubric-notes.json) | Q09 外部销量的起算年份和 Q10 历史补助基准年度的题意记录。 |
| [historical-harbor-commands.json](historical-harbor-commands.json) | 模型历史实测命令。 |

诊断分的满分为 100。Harbor reward 为 1 代表交付满足严格验收。按历史 12 题口径，DeepSeek 和 GPT 分别通过 2 题和 0 题。用新版评分规则离线重算同一批原卷后，分别通过 2 题和 1 题。Q09 的 DeepSeek 原卷按次年起量增另行复算为 100 分。[Q09 次年起量增复算](q09-alternate-timing.json)

原始 JSON 保留试次当时的路径和校验信息。完整的旧版题集、对照工作簿、评分预检及 Disney 补充实验可在原交付提交查看。[完整交付归档](https://github.com/xinyunluuu/dcfeval-takehome/tree/b7d4cb392c792f21007381d13abea46cc61358a0)
