# 工作流：一轮实验怎么走

本文件描述**人能照着做**的流程。机器可执行的判定只有两个脚本：
`scripts/validate_records.py`（记录合法）与 `scripts/build_index.py --check`（索引一致）。
其余都是行为约定。

## 0. 职责边界

```
KDA            ── 执行工具、契约、路径约束、回滚、证据门（已有，不在本仓库）
kernel-lab     ── 任务台账、实验记录、项目技能、索引与报告（本仓库）
算子 Fork      ── 生产实现、独立分支、提交与 PR
设备环境        ── 实际测试与性能采样（下一阶段接入）
```

- **不要**在 kernel-lab 根目录运行 `kernelpilot init`。
- 真正的执行契约建立在**独立算子工作区**，由 KDA 生成 `.kernelpilot/task.yaml`。
- 本仓库的 `task.json` 是**台账**，字段更少、只读约束更多，**不能**当 `task.schema` 用。

详见 `docs/kda-integration.md`。

## 1. 一轮的九个动作

### ① 选任务

从 `reports/INDEX.md` 的「任务总览」挑一条，或新建（见第 3 节）。
先看 `blocked_by`：阻塞未解除的任务不要假装能推进。

### ② 写计划（`skills/lab-plan`）

产出：一个可证伪假设 + 预算 + 停止条件。
落点是本轮 run 记录的 `hypothesis` 字段，**执行前**写。

### ③ 检查约束

| 检查 | 从哪看 |
| --- | --- |
| 语义不能变 | `task.json.semantics` |
| 判据不能改 | `task.json.correctness_criteria` |
| 只能改这些路径 | `task.json.paths.allowed` |
| 这些不能碰 | `task.json.paths.frozen` |
| 预算 | `task.json.budget` |

要改其中任何一项，先改任务记录并说明理由——不要在实验里悄悄改。

### ④ 执行

在**独立算子工作区**执行。kernel-lab 只记录命令文本，不执行任何命令。

记录要求：`role`、`argv_text`、`exit_code`。没跑就写 `null`，不要写 `0`。

### ⑤ 失败就分层（`skills/lab-debug`）

分层初筛：契约可解析（第 0 层）→ 环境与驱动 → 编译链 → 运行时加载 → 算法实现 → 测试判据 → 测量方法。

产出：故障阶段、已确认事实、竞争假设（≥2）、最小判别实验。

### ⑥ 收证据

| 场景 | `location_type` | `read` / `available` |
| --- | --- | --- |
| 文件在 `evidence/` 下 | `repo_artifact` | 都 `true`，并给 `sha256` |
| 内部目录，不入库 | `controlled_store` | 读到 `true`，可达 `true` |
| CI 运行页等外部系统 | `external_ref` | 按实际写 |
| 找不到 | `none` | 都 `false`，`kind: absent` |

公开仓库**不放原始日志**，只放脱敏指针与哈希。见 `evidence/README.md`。

### ⑦ 判定（`skills/lab-verify`）

三个字段分别填，不要合成一个结论：

- `verification.correctness`：`pass` / `fail` / `not_run`
- `verification.performance`：`accepted` / `rejected` / `not_evaluated`
- `verification.scope`：`within` / `exceeded` / `not_checked`

### ⑧ 写记录 → 校验 → 重建索引

```bash
python scripts/validate_records.py
python scripts/build_index.py
```

### ⑨ 收尾

`decision.outcome` 必须落在：`keep` / `reject` / `revert` / `blocked` / `stop` / `no_decision`。

**有证据地停止、回退、归档都是有效结果。**

## 2. 记录分类（每轮必选其一）

| `record_class` | 含义 | 允许出现的断言 |
| --- | --- | --- |
| `actual` | 本轮真实执行 | 完整断言；必须 `original_evidence_reviewed=true` |
| `historical_report` | 转述历史结论 | 不得在原始证据未复核时写 `performance: accepted` 或 `keep` 之外的强断言 |
| `synthetic` | 合成 fixture | 只能用于工具回归；`task_id` 必须以 `synthetic-` 开头 |

索引把 `synthetic` 与 `historical_report` 各自单独成节，**都不进**实际执行成果统计。
实际执行任务与历史转述任务分开计数，原因见 §2.4。

## 2.1 工作类型 `kind`

| `kind` | 含义 |
| --- | --- |
| `adaptation` | 把一个算子的实现移植/适配到某后端，语义保持不变 |
| `optimization` | 在同一后端上改进性能 |
| `workflow_drill` | 不针对具体算子，只演练执行器契约、工具链或记录流程；**不得**作为适配或优化成果计入 |

`workflow_drill` 是 2026-11-30 加的第三个取值。加上它的原因：第一版只有
`adaptation` / `optimization`，一次纯流程演练要么被迫塞进这两类（失实），
要么建不出独立任务。它**不**放宽任何门禁：性能数字仍需要 benchmark 命令与可达证据，
`record_class` 仍按 `synthetic` / `actual` 各自规则校验。

## 2.2 三个独立维度：`kind` / `status` / `record_class`

这三个字段一起看才是一条完整的状态，**任何一个都不能顶替另外两个**：

| 维度 | 字段 | 取值 | 回答什么问题 |
| --- | --- | --- | --- |
| 工作类型 | `kind` | `adaptation` / `optimization` / `workflow_drill` | 这一轮在做哪类工作 |
| 任务进展 | `status` | `planned` / `in_progress` / `blocked` / `stopped` / `done` | 这条任务推进到哪了 |
| 证据来源 | `record_class` | `actual` / `historical_report` / `synthetic` | 这些结论是怎么来的 |

常见的错误组合，以及为什么错：

| 说法 | 为什么错 |
| --- | --- |
| 「任务 `done` 了，所以适配成功」 | `done` 只表示这条任务本轮收尾；成功率取决于 `verification` 三个字段，缺证据时仍是 `not_run` / `not_evaluated` |
| 「优化任务结束了 ⇒ 优化成功」 | 未达目标可以有证据地停止（`stop` / `done` + `performance: rejected` / `not_evaluated`）。**「任务结束」不等于「达到目标」** |
| 「适配受阻 ⇒ 这条任务没价值」 | `blocked` 是有效结果；适配的 `blocked` 记录的是一次真实的现场定位，不是失败 |
| 「历史报告里写了通过 ⇒ 记成 `actual`」 | 转述不改来源。回填历史材料只能记 `historical_report`，且原始证据未复核时 `original_evidence_reviewed: false` |
| 「`workflow_drill` 也算一条适配成果」 | 演练不计入适配或优化成果，索引里也不进真实成果统计 |
| 「CPU 上跑过 ⇒ 是 `synthetic`」 | 在 CPU 上**真实执行**与合成 fixture 是两件事；`synthetic` 指人为构造的样例数据 |
| 「没用设备 ⇒ 只能是 `synthetic`」 | 是否使用设备与证据来源类别**不是同一个维度**：CPU 上的真实执行仍是 `actual`（只要命令与退出码可查），只是 `verification` 里不能写设备结论 |

一句话：**`done` ≠ 验收通过 ≠ `target_reached`；`historical_report` 不因回填自动变 `actual`；
`workflow_drill` 不计入成果。**

## 2.3 两类任务：适配与优化

`kind` 不是标签，它决定**入口、流程、验收问题和停止条件**。同一份记录格式，两类任务问的问题不同。

### A. `adaptation`：让算子在该后端按约定跑对

**目标**：通过规定入口（这里是官方 `flagos-optest` 两阶段）在指定后端正确运行，并完成约定验收。

**流程**：

1. **固定语义与环境**：算子语义、输入范围、判据、允许改的路径、冻结路径、预算。
2. **复现失败**：官方入口跑一次，留下退出码与原始产物。
3. **定位阶段**：按第 0 层 + 六层初筛（见 `skills/lab-debug`）。
4. **最小范围修复**：优先在后端目录内解决；要动公共文件先登记授权与调用方检查结论。
5. **确认实际分派**：证明官方入口真的执行到了你的实现——不是「我以为它调了」。
6. **正确性**：官方判据通过，退出码可查。
7. **benchmark 与准入检查**：同设备、同口径；没有基线就写 `null`。
8. **交付**：记录 + 证据 + 未完成项。

**验收要分别回答六个问题**（不要合成一个「通过」）：

| # | 问题 | 典型证据 |
| --- | --- | --- |
| 1 | 环境是否可用 | 设备可见性、驱动/镜像身份、容器约束 |
| 2 | 能否编译启动 | 编译退出码、产物、launch 是否发生 |
| 3 | 官方入口是否命中你的实现 | 分派证据（对象身份、调用点、日志） |
| 4 | 正确性是否符合 | 官方判据 + 退出码 + 计数 |
| 5 | 测速是否有效 | 测量范围/单位/warmup/采样/统计量/波动 |
| 6 | 是否满足契约性能准入 | 目标比值与同设备基线 |

**硬边界**：

- 私有 kernel 的诊断通过**不能**替代官方验收；诊断覆盖补齐（例如「已执行覆盖 75/75」）
  只说明「在这些检查里没问题」，不说明官方入口通过。
- benchmark 内部正确性失败时，**不宣称性能验收通过**，即使延迟数字好看。
- 一份轮次记录只能覆盖一个主要决策；诊断轮不要顺手改实现。

### B. `optimization`：在语义与正确性不变的前提下相对固定基线取得收益

**目标**：相对**固定基线**取得可复现的收益，且不破坏语义与正确性。

**流程**：

1. **固定已验证版本**：基线必须是「已经验收通过」的那个 commit，而不是「上次跑得挺快」的版本。
2. **建立基线**：同设备、同输入、同口径，先测基线。
3. **定位瓶颈**：用 profile 指认热点，不靠猜。
4. **提出可证伪候选**：一次一个改动，写清「如果成立会看到什么」。
5. **实现 + 正确性**：正确性不过的候选不进入性能比较。
6. **同条件 A/B**：同设备、同输入、同 warmup、同采样。
7. **退化与适用范围检查**：其他形状/dtype 是否变慢；边界配置是否退化。
8. **去留**：`keep` / `reject` / `revert`，写理由。
9. **交付**：基线身份、输入、配置、原始样本、正确性、热点与完整调用耗时、波动、退化、去留理由。

**记录必须包含**：基线身份（commit + 环境）、输入与配置、原始样本（不是只写平均值）、
正确性结论、热点位置与完整调用耗时、波动、退化检查、去留理由。
缺任一项，加速比只能进 `notes`，不能进 `performance.speedup`。

**未达目标不是失败**：可以有证据地停止（`decision.outcome: stop`），把「为什么这条路走不通」
写清楚。**但不能把「任务结束」显示成「优化成功」**——`status: done` 与
`performance: accepted` 是两件事。

### C. 两类任务怎么衔接

- 适配验收通过后，**先把 commit、环境、测试、已知限制固定下来**，再谈优化。
- 后续若有独立的性能目标，**新建一条 `optimization` 任务**并关联那个已验证版本，
  不要在适配任务的记录里顺手塞性能结论。
- 适配修复「顺带变快」时，只有在**同设备、同口径**的性能对照下才能宣称收益；
  否则只写「本次修复不涉及性能评估」。
- 适配与优化尽量分成不同提交、不同轮次；确实无法拆分时，要在记录里说明原因，
  并分别给出正确性与性能两组独立结论。

## 2.4 转述材料怎么落账（历史报告、离线验证、别人的设备）

一条材料要落成记录，先问三个问题：

1. **有没有设备进程？** 没有设备的 CPU 验证也可以很硬（例如定点模型 + 独立双参考），
   但它证明的是「模型自洽」，不是「算子在该卡上正确」。
2. **有没有可查的命令与退出码？** 有 ⇒ 可能是 `actual`；原件根本没记 ⇒ 保持 `null`，
   不要补 0，也不要为了凑字段编一条命令。
3. **本仓库是否独立复核过原始产物？** 只读到汇总报告 ⇒ `original_evidence_reviewed: false`。

落账方式：

| 材料形态 | 落法 |
| --- | --- |
| 本轮真实执行、有命令与退出码 | 记进对应 `actual` 任务 |
| 别人/过去执行的原始产物，本轮只读并复核 | 仍可 `actual`，但 `provenance` 要写清「非本机执行、只做复核」 |
| 只有汇总报告或转述，原始日志不可达 | `historical_report`；必要时**另建任务**承载 |
| 合成 fixture | `synthetic`，`task_id` 以 `synthetic-` 开头 |

**为什么有时要另建任务**：`run.record_class` 必须与 `task.record_class` 一致。
如果一条 `actual` 任务里塞进一条纯转述的记录，要么把任务整体降级（等于抹掉真实执行），
要么把转述写成实测（等于伪造）。两者都不行，所以给转述材料一个独立的
`historical_report` 任务，并在 `provenance` 里写明它服务哪个适配任务。

**台账编号与原始实验轮次**：允许台账 `round` 与原始实验轮次不同号（历史遗留），
但必须在任务的 `errata.md` 里给出「台账编号 ↔ 原始实验轮次」映射表。
**不重编历史 `run_id` 与 `round`**；新记录保持唯一、可追溯。

## 2.5 两类任务的最小填写示例

下面两段是**填写示意**，不是记录（不会被校验器读取）。都基于 `templates/task.template.json`
与 `templates/run.template.json`，只列出两类任务真正不同的字段。

适配任务：

```json
{ "kind": "adaptation", "status": "blocked",
  "goal": { "metric": "官方 optest 两阶段是否通过", "unit": null, "direction": "minimize", "target_ratio": null },
  "verification": { "correctness": "not_run", "performance": "not_evaluated", "scope": "within" },
  "decision": { "outcome": "blocked", "reason": "官方入口未命中实现：注册器只写顶层包算子名，测试读模块属性" } }
```

优化任务：

```json
{ "kind": "optimization", "status": "done",
  "goal": { "metric": "kernel latency", "unit": "ms", "direction": "minimize", "target_ratio": 0.95 },
  "verification": { "correctness": "pass", "performance": "rejected", "scope": "within" },
  "decision": { "outcome": "stop", "reason": "三个候选均未达 5% 目标，最好 1.02×，按预算停止并保留数据" } }
```

读法：上面两条的 `status` 都不代表「成功」。第一条是阻塞，第二条是**有证据地停止**——
`done` + `performance: rejected` 的准确含义是「这条优化任务收尾了，但没有达到目标」。


## 3. 新建任务

```bash
mkdir -p tasks/<task_id>
cp templates/task.template.json tasks/<task_id>/task.json
# 编辑：task_id 必须与目录名一致
```

必填项见 `schemas/task.schema.json`。最小可用集合：

- `task_id` / `record_class` / `kind` / `title`
- `operator`（含 `source_repo`）
- `target`（`backend` / `device` / `language` / `device_access`）
- `semantics`（≥10 字符，说清不变量）
- `correctness_criteria`（≥1 条，可判定）
- `paths.allowed` / `paths.frozen`
- `goal` / `budget.max_rounds` / `stop_conditions`
- `status` / `next_step` / `provenance`

未知字段写 `null`，不要写 `0` 或猜测值。

## 4. 新建一轮记录

```bash
mkdir -p experiments/<task_id>
cp templates/run.template.json experiments/<task_id>/R-<task_id>-00N.json
# run_id 必须与文件名（去 .json）一致；task_id 必须与目录名一致
```

## 5. 校验器实际查什么

| 类别 | 检查 |
| --- | --- |
| 结构 | JSON Schema Draft 2020-12（`jsonschema` 库），必填、类型、枚举、正则、date-time |
| 身份 | `task_id` = 目录名、`run_id` = 文件名、run 的 `task_id` 存在、`round` 不重复 |
| 计数 | `passed+failed+skipped+errors == collected`；未运行必须全 `null` |
| 声明 | `correctness=pass` 必须有 `exit_code=0` 的正确性命令与 `failed=0`、`passed>0` |
| 实测 | 有性能数字必须有 benchmark 命令 + 退出码 + 已读且可达的证据 |
| 分类 | run 与 task 的 `record_class` 必须一致；`synthetic` 任务必须 `synthetic-` 前缀 |
| 口径 | latency 单位必须在 {ms,us,ns,s}；有数字必须有范围/统计量/warmup/采样≥2 |
| 基线 | `baseline_available=false` 时不得有 `baseline_value`/`speedup`/`reduction_pct` |
| 算术 | `speedup` 与 `reduction_pct` 由基线与候选值重算比对（容差 0.5% / 0.5pp） |
| 跨卡 | 基线设备 ≠ 候选设备时不得有加速比或降幅 |
| 冻结 | 改动**声明**命中 `frozen` 前缀必须带授权引用，否则本轮判无效 |
| 路径 | 禁止绝对路径、盘符、`..`；`implementation_paths` 必须在 `allowed` 内 |
| 证据 | `repo_artifact` 必须存在且 `sha256` 匹配；`kind=absent` 时 `read` 必须为 false |
| 重复 | `task_id` / `run_id` / (`task_id`,`round`) / 单轮内 `evidence_id` 均不得重复 |
| 泄露 | 扫描私钥、GitHub token、AWS key、明文口令、带凭据 URL |

**校验器从不执行记录里的命令**，只把它当文本读取。

### 冻结路径检查的边界（不要读多）

上表"冻结"与"路径"两行，比对的对象是**记录里声明的** `implementation_paths`。
它**不能**证明实际工作树的 diff 没有越界——如果一轮真的改了测试文件却没有把它写进
`implementation_paths`，校验器看不到。

因此每一轮收尾还要人工看一眼：

```bash
git diff --stat            # 实际改了哪些文件
git status --short         # 有没有未声明的改动
```

PR 的文件列表也是这项证据的一部分。"记录校验通过"**不**等于"范围没有越界"。

## 6. 索引生成

`scripts/build_index.py` 输出 `reports/INDEX.md` 与 `reports/index.json`：

- 统计：任务总数拆成 `actual` / `historical_report` / `synthetic` 三项分开计数，
  记录数按同样口径分开；**没有**“适配成功数”“优化成功数”这种汇总行
- 任务总览（实际执行）：类型 `kind`、状态、最新轮次、决策、
  **验收摘要（正确性 / 性能 / 范围）**、下一步
- 历史转述任务：单独一张表，标注不计入实际执行成果
- 同一算子的多后端视图（按 operator 聚合，出现第二个后端时自动列出）
- 阻塞与停止
- 证据入口（每条证据的来源类别、位置、类型、是否读到、是否可达）
- 合成示例单独成节

`验收摘要` 是把 `verification.correctness / performance / scope` 三项原样拼起来展示，
脚本**不**由它们推导“成功/失败”字样，也**不**看 `status`。理由：
现有字段不足以机器判定验收（例如“官方入口是否命中”“基线是否同卡”都在记录的自由文本里），
硬凑一个布尔值只会制造假信号。判断留给读的人，脚本只保证三件事分开显示、历史与实际分开计数。

输出**不含时间戳**，同样输入必然得到逐字节相同的结果，因此 `--check` 可以在 CI 里比对。

## 7. CI 做什么 / 不做什么

| 做 | 不做 |
| --- | --- |
| 在本仓库跑离线单测 | 连 SSH / 连设备 |
| 校验记录 | 运行任何算子代码 |
| 比对索引是否最新 | 调用模型 API |
| 打印 Actions Summary | 自动提交生成文件 |

工作流名称：**实验记录与工具校验**。绿色只代表记录与工具检查通过。
