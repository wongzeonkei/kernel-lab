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

索引会把 `synthetic` 单独成节并**排除**在成果统计之外。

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

- 任务总览（状态、最新轮次、决策、正确性、性能、下一步）
- 同一算子的多后端视图（按 operator 聚合，出现第二个后端时自动列出）
- 阻塞与停止
- 证据入口（每条证据的来源类别、位置、类型、是否读到、是否可达）
- 合成示例单独成节

输出**不含时间戳**，同样输入必然得到逐字节相同的结果，因此 `--check` 可以在 CI 里比对。

## 7. CI 做什么 / 不做什么

| 做 | 不做 |
| --- | --- |
| 在本仓库跑离线单测 | 连 SSH / 连设备 |
| 校验记录 | 运行任何算子代码 |
| 比对索引是否最新 | 调用模型 API |
| 打印 Actions Summary | 自动提交生成文件 |

工作流名称：**实验记录与工具校验**。绿色只代表记录与工具检查通过。
