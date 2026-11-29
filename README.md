# DCFEval

12 道从空白工作簿完成的 DCF 建模任务，覆盖 Microsoft、Disney 和 Intel。Agent 根据财报和模拟经营材料预测现金流、估值并交付可编辑的 Excel。评分器核对取数、业务口径、估值公式，并改动输入检查工作簿是否正确重算。

## 题目与生成

固定公司披露和题族规则后，生成器按种子产出预算、任务说明、参考表和隐藏检查。十个通用题族可批量生成，Q05 酒店和 Q12 Altera 在主流程中沿用冻结案例。Q04 从订单和续约资料估计可交付收入，Q10 从设备资料估计稳定期维持性资本支出。[Harbor 任务](DCFEval/) · [生成代码](generator/) · [财报来源](sources/manifest.json)

![DCFEval 的四项评测能力。左侧是事实识别、假设推导、估值计算和工作簿联动的测法，右侧标明对应的原卷或对照证据及其支持的结论。](设计附录/dcf-review-pipeline.png)

```mermaid
flowchart TD
    FACT["识别事实与估值范围<br/>核对披露时点和去并表事项"] --> PARAM
    PARAM["从经营事实推导假设<br/>分别核对来源、推导与专业约束"] --> CALC
    CALC["正确计算现金流与估值<br/>按本卷输入复算，检查专项与汇总值"] --> LIVE
    LIVE["保持工作簿联动<br/>改值重算，检查应变与不变"]
    FACT -.-> F12["Q12 原卷：修正短期投资输入后，九个基准输出恢复"]
    PARAM -.-> F45["Q04、Q10 对照：接受不同有据选参，拒绝重复计收入或把折旧当维持支出"]
    CALC -.-> F07["Q07 原卷：九个基准估值数一致，专项现金调整仍偏离"]
    LIVE -.-> F09["Q09 原卷：两组价格干预通过，来源字段另有交付问题"]
    classDef core fill:#e8f2fb,stroke:#47759f,color:#142d45
    classDef audit fill:#fff2d7,stroke:#a16d21,color:#422b10
    class FACT,PARAM,CALC,LIVE core
    class F12,F45,F07,F09 audit
```

## 文件树

```text
dcfeval-takehome/
├── README.md
├── DCFEval/                 12 道正式 Harbor 任务
│   └── <task-id>/
│       ├── instruction.md   题面与输出接口
│       ├── task.toml        Harbor 配置
│       ├── environment/     Agent 可见材料和运行环境
│       ├── solution/        Oracle 入口和参考表
│       └── tests/           评分程序和隐藏检查
├── generator/               批量造题与评分源码
├── runtime/                 Docker 镜像构建入口
├── sources/                 原始公司披露
├── frozen/                  固定案例的生成依赖
├── results/                 模型原卷、Oracle 和对照回执
└── 设计附录/                 README 使用的流程图
```

## 运行

需要 Python 3.11+、Docker 和 Harbor 0.27.0。以下命令从仓库根目录执行。发布版 **12 道 Oracle 全部通过**，30 个正反对照均符合预期。[Oracle 回执](results/oracle-index.json) · [正反对照结果](results/control-results.json)

```bash
python3 runtime/build_images.py --build-base
harbor run -p DCFEval -a oracle -e docker -n 1 -k 1 -r 0 --no-force-build
```

生成新种子时另需 Beautiful Soup、lxml、openpyxl 和项目使用的 Node 工作簿运行时（`@oai/artifact-tool`）。下列命令在新目录生成 12 题。[新种子校验](results/seed-check.json)

```bash
python3 generator/generate_reviewed.py --seed 260512 --output /tmp/dcfeval-v3
python3 generator/operating_release.py --seed 260512 --base /tmp/dcfeval-v3/DCFEval --output /tmp/dcfeval-v4
```

## 模型实测

DeepSeek V4 Pro 和 GPT-5.6 Sol 各有 12 份 Harbor 原卷。表中为历史诊断分，满分 100。发布版有 10 道题与原卷的题面和材料一致。Q04、Q10 的历史分数对应旧题面，发布版的证据来自 Oracle 和正反对照。[原卷、离线复评与通过判定](results/model-scores.csv) · [实测 Harbor 命令](results/historical-harbor-commands.json)

| 题目 | DeepSeek V4 Pro | GPT-5.6 Sol | 实测题面 |
|---|---:|---:|---|
| Q01 Activision 全年可比基数 | 100 | 77 | 与发布版一致 |
| Q02 预收合同的履约与收现 | 100 | 60 | 与发布版一致 |
| Q03 数据中心融资租赁 | 55 | 52 | 与发布版一致 |
| Q04 Intelligent Cloud 增长与产能 | 54 | 39 | 旧版 |
| Q05 酒店装修与间夜 | 42 | 97 | 与发布版一致 |
| Q06 Hulu 订阅节奏 | 52 | 75 | 与发布版一致 |
| Q07 内容制作摊销与付款 | 91 | 31 | 与发布版一致 |
| Q08 Hulu 有限期节税 | 27 | 77 | 与发布版一致 |
| Q09 Foundry 内部交易 | 67 | 94 | 与发布版一致 |
| Q10 晶圆厂投资与认证 | 69 | 56 | 旧版 |
| Q11 重组义务与人员节省 | 67 | 77 | 与发布版一致 |
| Q12 Altera 持续经营与股权桥 | 48 | 93 | 与发布版一致 |


## 失败案例

- **Q07 · 现金调整口径。** DeepSeek 的 9 个基准估值输出都对，仍漏了专项现金调整中的摊销加回。单看估值结果会放过这类错项。[原卷与复评](results/model-runs/Q07-ds/)
- **Q09 · 评分器要识别等价输入。** GPT 把现金和短投分别登记。新规则逐项改值，验证两项都能传导到股权价值，原卷从 94 分复评为 100 分。首年销量增速的题意歧义另有记录。[原卷与复评](results/model-runs/Q09-gpt/) · [题意记录](results/rubric-notes.json)
- **Q11 · 现金时点和终值。** DeepSeek 漏掉两期已确认的重组付款，企业价值公式也漏加终值现值。两处错误可在一个工作簿中独立定位。[原卷与复评](results/model-runs/Q11-ds/)

[结果目录与统计口径](results/) · [完整交付归档](https://github.com/xinyunluuu/dcfeval-takehome/tree/b7d4cb392c792f21007381d13abea46cc61358a0)
