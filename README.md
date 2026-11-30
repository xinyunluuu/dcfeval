# DCFEval｜把真实披露变成可复核的 DCF 工作

一张 DCF 表要用于下一轮决策，新信息就得沿着正确的假设进入现金流。订单增长时，交付能力决定有多少订单能变成收入。收到其他渠道的新线索时，原渠道的转化率应保留。**DCFEval 验收 Agent 能否判断证据支持哪些修改，以及 Excel 能否正确传导这些修改。**

主集要求 Agent 从空白工作簿搭建 DCF。材料来自 Microsoft、Disney 和 Intel 的公开披露及配套经营资料。部分任务给定预算与估值政策，检验取数和建模执行。Q04、Q05、Q10 让 Agent 从材料推导可选参数。补充任务用同一份底稿检验新信息到来后的修订。题目可批量生成，两款模型均完成主集实测。[造题方法](#题目如何规模化生成) · [模型实测](#模型实测分数) · [复现命令](#如何运行)

## 这套 benchmark 解决什么问题

**基准估值算对了，这张表在下一轮还能用吗？** 三个验收设计分别检查真实估值工作中容易混在一起的判断。

| 要判断什么 | 怎样验，实际验出了什么 |
|---|---|
| **不同的预测能否都有道理** | Intel 晶圆厂题 Q10 让 Agent 根据设备记录选择更新周期。6 年和 8 年都符合该实例的材料，两份工作簿各按自己的周期计算维持性资本开支和终值，都通过了。评分器核对证据，再按答卷的取值重算。 [合法对照与复核](evaluation/release-v4.2/复评报告.md) |
| **经济约束是否真的写进了公式** | 微软云业务题 Q04 有一份故意漏掉交付上限的表。产能充足时，基准值全部正确，诊断分仍有 98 分。评分器在原表副本里收紧交付上限，发现收入没有随之下调，整题未通过。 [错表回执](evaluation/release-v4.2/replay/q04-ms24-ignore-delivery-limit/scorecard.json) |
| **读到新证据后，是否知道该查什么** | Disney 修订任务把同一事件分成两卷，一卷给出动作，一卷要求 Agent 自行判断。第三组 B 卷里，GPT 保留了正确的基准和联动，却把待查事项填成工程签发。真正需要补查的是国内同季直销转化，因为新消息只涉及国际代理询单。这项失分指向证据适用范围。 [原卷复核](evaluation/冻结实测/实测结果.md#disney-配对观测) |

这套验收也约束评分器本身。Q09 的 GPT 原卷通过两项价格检查，评分器却跳过了合法的现金拆项。用同一份表逐项改值，复核分从 94 升到 100。Disney 的失分适合用来构造“哪条证据支持哪项预测”的训练样本。Q09 的差异则用来改进输入识别，再用同一份原卷做回归。[三个实测案例](#失败案例与改进方向) · [造题与验收设计](generator/README.md)

## 题目如何规模化生成

每个题型先定义一次业务规则，写清用哪些披露、哪些参数可以抽样，以及答案和评分应怎样随输入变化。每次出题，`generator/generate.py` 用同一组参数生成题面、材料、参考工作簿和评分数据。换一个随机种子（seed），这四项会一起更新，无需逐题写答案或改评分规则。

### Q10 示例

Agent 要从可比设备的更新记录中选一个周期，估算 Intel 晶圆厂每年维持产能所需的资本支出。把 seed 从 `260511` 换成 `260512`，三个地方随之更新。

1. **经营台账。** 两组可比设备的更新记录从 6 年和 8 年变为 8 年和 10 年。
2. **参考工作簿。** 参考表取可比区间的下限，更新周期从 6 年变为 8 年。按同一组设备台数、报价和厂务费用计算，年均维持性资本支出从约 384 百万美元降到 298 百万美元，并传导到终值。
3. **验收。** 可接受区间从 6–8 年更新为 8–10 年。评分器核对 Agent 的选值和依据，再按它实际选择的周期重算现金流和估值，因此有依据的不同取值都可以通过。

### 自动生成的范围

| 扩展方式 | 可以复用什么 | 需要人工做什么 |
|---|---|---|
| 现有公司和题型，生成新实例 | 程序按 seed 产出预算或台账、题面、参考表和验收文件。 | 无需逐题操作。 |
| 新公司，沿用已有业务机制 | 经营公式、DCF 工作簿结构和验收方法。 | 选定披露，核对财年、分部和单位，把所需字段接入题型规格。 |
| 新业务机制 | 材料处理、工作簿生成、折现汇总和评分框架。 | 定义新机制怎样影响现金流，选定证据并写明验收条件。 |

主集共 **12 道任务**，均由统一入口产出。其中 10 道支持换 seed 生成新实例，另外两道按固定规格输出。[完整造题方法](generator/README.md)

### 主集覆盖的业务

- **建立收入预测。** Q01 处理 Activision 的全年可比基数，Q04、Q05、Q06 分别把云订单和产能、酒店可售间夜、Hulu 订阅节奏转成收入。
- **把经营事项换算成现金流。** Q02 区分合同履约与收现，Q03 处理数据中心融资租赁，Q07 拆开内容制作付款与摊销，Q08 处理有限期税收利益，Q11 排程重组付款和人员节省。
- **确定哪些业务和资产进入估值。** Q09 在集团层面抵销 Foundry 内部交易，Q10 区分晶圆厂投产、客户认证和设备更新对估值的影响，Q12 判断 Altera 交易如何改变持续经营范围和股权价值。

公开披露提供公司的历史数据、业务背景和会计口径。Q04、Q10 补充了明确标注的模拟台账和预算，让 Agent 能从订单、续约或设备更新记录推导有依据的预测参数。[生成清单](evaluation/release-v4.2/generation_manifest.json)

## 模型实测分数

每格是“百分制诊断分 / 整题是否通过”。例如 `91 / 0` 表示诊断分 91 分，整题未通过。Harbor reward 为 1 时表示通过。**正式分**来自模型交表时的验收，**复核分**来自对同一份 Excel 的离线重评。每道题、每个模型展示一份有效答卷。[数据与复现索引](reports/评测报告.md)

- **DeepSeek V4 Pro** 使用 DeepSeek 官方 API `https://api.deepseek.com`。
- **GPT‑5.6 Sol** 使用第三方中转服务 `https://api.shubiaobiao.cn/v1`，表中为该接口上的一次实测。

| 题目 | DeepSeek 正式 | DeepSeek 复核 | GPT‑5.6 Sol 正式 | GPT‑5.6 Sol 复核 |
|---|---:|---:|---:|---:|
| Q01 Activision 全年可比基数 | 100 / 1 | 100 / 1 | 77 / 0 | 77 / 0 |
| Q02 预收合同的履约与收现 | 100 / 1 | 100 / 1 | 60 / 0 | 66.5 / 0 |
| Q03 数据中心融资租赁 | 55 / 0 | 55 / 0 | 52 / 0 | 52 / 0 |
| Q04 Intelligent Cloud 增长与产能 | 91 / 0 | 100 / 1 | 43 / 0 | 43 / 0 |
| Q05 酒店装修与间夜 | 42 / 0 | 49 / 0 | 97 / 0 | 99 / 0 |
| Q06 Hulu 订阅节奏 | 52 / 0 | 75 / 0 | 75 / 0 | 75 / 0 |
| Q07 内容制作摊销与付款 | 91 / 0 | 91 / 0 | 31 / 0 | 36 / 0 |
| Q08 Hulu 有限期节税 | 27 / 0 | 27 / 0 | 77 / 0 | 77 / 0 |
| Q09 Foundry 内部交易 | 67 / 0 | 67 / 0 | 94 / 0 | 100 / 1 |
| Q10 晶圆厂投资与认证 | 47 / 0 | 62 / 0 | 50 / 0 | 55 / 0 |
| Q11 重组义务与人员节省 | 67 / 0 | 71 / 0 | 77 / 0 | 77 / 0 |
| Q12 Altera 持续经营与股权桥 | 48 / 0 | 48 / 0 | 93 / 0 | 93 / 0 |

正式通过数为 DeepSeek **2/12**、GPT **0/12**。按表中采用的 Q09 首年量增规则，复核通过数分别为 **3/12** 和 **1/12**。[逐题成绩与通过率](evaluation/release-v4.2/12题成绩总表.md)

Q04、Q10 使用经营证据版的补测成绩。全表有 7 道题的实测题面及经营材料与发布版一致。Q03、Q06、Q08、Q09 有题面文字差异，Q10 在补测后明确了补助口径。[实测题面与发布版逐题对照](evaluation/release-v4.2/题面与实测对照.md)

### Disney 工作簿修订任务

三组 A/B 共用各自的起始工作簿、增量材料和验收规则。A 卷额外给出修改指令，B 卷由 Agent 判断该调整哪些假设。三组分别考重新排程、更新预测和保留基准。两款模型各通过 **4/6**。[配对设计与验收规则](data/设计附录/新证据下修订估值.md) · [Disney 修订实测](evaluation/冻结实测/实测结果.md)

## 失败案例与改进方向

### Q07 · 每股价值正确，现金流明细有错

DeepSeek 算对了每股价值等九个结果，但在内容制作的现金流调整行只扣了实际付款，漏加回已计入费用的摊销。可补充会计入账与实际付款分开的训练样本，再单独改动摊销金额，检查现金流调整行是否正确更新。

### Q09 · 两项价格检查通过，评分器仍扣了分

GPT 的表通过了改内部结算价和改对外售价的检查。评分器没识别分开填的现金和短期投资，跳过了这一项改值检查。复核时分别改动两个输入，确认估值都正确更新，得分从 94 恢复到 100。

### Q11 · 漏了两笔付款，也漏加了终值

DeepSeek 没把前两年应付的重组款列入现金流。它已经算出了终值并折算到估值日，但汇总企业价值时只加了前五年的现金流现值。后续可以分别复验两件事：Agent 能否从材料中找齐应付款并排进对应年份，以及汇总公式有没有把终值现值加进去。

[逐卷检查记录](evaluation/冻结实测/主集逐卷复核/逐题复核.md)

## 评分视角

```mermaid
flowchart TB
    accTitle: 从原始材料到评测诊断
    accDescr: Agent 从材料搭建并提交 Excel。评分器分别核对出处与假设、基准计算和改输入后的联动，给出整题判定和分项诊断。

    source["公开披露、台账与估值规则"] --> agent["Agent 从空白表搭建 DCF<br/>取数、定假设、算估值"]
    agent --> workbook["提交 Excel<br/>出处、可编辑输入、公式"]

    workbook --> evidence["出处和假设<br/>核对数字来源与取值依据"]
    workbook --> baseline["基准计算<br/>核对现金流和估值结果"]
    workbook --> response["改输入重算<br/>该变的更新，其余保持"]

    evidence --> report["整题通过判定与分项诊断"]
    baseline --> report
    response --> report

    classDef input fill:#f1f5f9,stroke:#64748b,color:#1e293b;
    classDef build fill:#eff6ff,stroke:#2563eb,color:#172554;
    classDef check fill:#fff7ed,stroke:#b45309,color:#431407;
    classDef outcome fill:#ecfdf5,stroke:#047857,color:#064e3b,stroke-width:2px;
    class source input;
    class agent,workbook build;
    class evidence,baseline,response check;
    class report outcome;
```

## 如何运行

在仓库根目录或解压后的交付目录运行。两条 Oracle 路径均需要 Python 3.11+、Docker 和 Harbor。

### 复跑发布题包

```bash
python3 data/runtime/build_images.py --build-base --task-set DCFEval
harbor run -p DCFEval -a oracle -e docker -n 1 -k 1 -r 0 --no-force-build
```

### 验收重新生成的题包

生成参考表还需要 Codex 的 Node.js 和 `@oai/artifact-tool` 运行时，生成器从 `~/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/` 加载。以下命令会在临时目录生成、构建并验收同一套题。

```bash
python3 -m pip install -r generator/requirements.txt
generated_dir="$(mktemp -d)"
python3 generator/generate.py --seed 260511 --output-root "$generated_dir"
python3 data/runtime/build_images.py --build-base --task-set "$generated_dir/DCFEval"
harbor run -p "$generated_dir/DCFEval" -a oracle -e docker -n 1 -k 1 -r 0 --no-force-build
```

### 运行模型实测

下面用 DeepSeek 官方 API 运行发布题包中的 Q04。先构建发布题包镜像，并在环境中设置 `DEEPSEEK_API_KEY`。比较模型前，按预检记录锁定题面、工具、轮数及推理配置。

```bash
harbor run -p DCFEval -e docker -o runs \
  --job-name deepseek-q04 -a terminus-2 -n 1 -k 1 -r 0 \
  --no-force-build --include-task-name q04-microsoft \
  -m deepseek/deepseek-v4-pro --base-url https://api.deepseek.com \
  --api-format openai_chat_completions --api-key-name DEEPSEEK_API_KEY
```

每道题的评分入口和验收文件位于 `tests/`。已有的全量重生成记录显示，12 份参考工作簿均通过本地 Docker 容器的 Oracle 验收。Oracle 验收无需模型 API。[Oracle 生成记录](evaluation/audits/unified-generation-oracle-results.json) · [运行参数与预检](evaluation/audits/)

## 交付内容

主集目录使用 `qNN-公司`。题号可关联原始实测、输入材料与评分记录。[新旧任务 ID 对照](generator/task_names.py) · [题面与实测对照](evaluation/release-v4.2/题面与实测对照.md)

```text
DCF12-笔试交付/
├── README.md                         项目说明、结果和复现命令
├── DCFEval/<task-id>/                12 道 Harbor 任务
│   ├── instruction.md                完整估值假设、预测口径和输出接口
│   ├── task.toml                     Harbor 配置
│   ├── environment/                  Agent 可见材料与运行环境
│   ├── solution/                     Oracle 入口和参考工作簿
│   └── tests/                        独立验收脚本与私有预期值
├── generator/                        统一造题入口与依赖
├── data/                             来源、运行环境和设计图表
├── evaluation/                       审计、历史版本、模型回执和复核记录
└── reports/                          成绩与能力分析
```
