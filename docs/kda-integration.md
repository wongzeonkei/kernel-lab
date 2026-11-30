# KDA 集成：职责边界与现状

## 一句话

KDA 负责**执行**（契约、路径约束、回滚、证据门），kernel-lab 负责**记录**（台账、实验、索引）。
两者通过"同一个任务在两个地方各有一份合法表示"对接，**不共享 schema**。

## 版本：三种状态必须分开看

| 状态 | 值 | 含义 |
| --- | --- | --- |
| **已评估固定版本** | `02dbebf740526f957e1be2581d3538bfab506f67`（`enflame`，2026-11-20） | 本轮实际阅读并演练的版本。下文所有命令结果只对它成立 |
| **本地 checkout** | `02dbebf7…`，`git status` 干净 | 与已评估版本相同；路径不写入仓库 |
| **远端当前头** | `eeb97bfaab9afc8a3197275789bf1286b4d0b8de`（`enflame`，2026-11-26） | 比已评估版本新。本轮**没有升级、没有验证** |

远端提交标题：`feat(kernelpilot): route strategy selection and means into the generated prompt`。

> **"更近"不等于"已兼容"。** 远端比本地新，不构成升级理由；没有在设备上跑过完整流程之前，
> 换版本只会让"哪个版本出问题"变得不可判定。

机器可读副本：`integrations/kda/version.json`。原始核实记录见 `docs/reuse-audit.md`。

### 与远端的静态差异（只读比对，未 checkout）

| 文件 | 结果 |
| --- | --- |
| `schemas/run-result.schema.json` | 相同 |
| `schemas/task.schema.yaml` | 有改动 |
| `scripts/kernelpilot.py` | 有改动 |
| `docs/evidence-format.md` | 有改动 |
| `docs/agent-flow.md` | 有改动 |
| `AGENTS.md` | 有改动 |

- 子命令集合**未变**，仍为 11 个。
- 唯一可见的契约层新增字段：`analysis.bottleneck_screen`（`enum: auto/disabled/required`，默认 `auto`），
  关联 `runs/bottleneck-screen.json` 与 `docs/bottleneck-localization.md`。
- 决定：本轮继续固定 `02dbebf7`，把差异记下来，等有设备能跑完整流程时再一起评估升级。

## 已实测的入口与退出码

`python scripts/kernelpilot.py <subcommand>`，在 Python 3.13.14 + PyYAML 6.0.4 下实际执行：

| 子命令 | 场景 | 退出码 | 结论 |
| --- | --- | --- | --- |
| `--help` | — | 0 | 11 个子命令全部可见 |
| `init` | 仓库外空工作区 | 0 | 生成 `.kernelpilot/task.yaml`（141 行**未填模板**）+ `AGENTS.md` |
| `validate` | 未填写的模板 | 2 | 报 5 条契约错误；**抛错前不执行 preflight** |
| `validate` | 合法 CPU 无设备契约 | 0 | `task contract and environment: valid` |
| `validate` | preflight 期望不满足 | 2 | 回显 preflight 实际输出后拒绝 |
| `prompt` | `--agent opencode` | 0 | 渲染 42 行提示词到 stdout，**不调用模型** |
| `strategy` | 无后端 profile 的 CPU 契约 | 0 | `route=benchmark_only`、`selected_profiler=null` |
| `verify` | 缺 KDA 证据文件 | 2 | 列出 7 个缺失证据文件 |

完整命令、输出摘要与两条受控失败见 `evidence/synthetic-kda-contract-drill-dryrun-transcript.md`。

**`validate` 是真门。** 它先做契约校验，再做 `environment.preflight`。契约不合法时累积全部错误
后抛错，**不执行任何环境命令**；preflight 输出不满足 `expect_stdout_contains` 时以非零退出码拒绝。
本轮能拿到退出码 0，是因为契约写成了 `target.backend: cpu` 并给了 CPU 上可达的期望值，
**不是**绕过了设备检查。

## 关键文件

| 文件 | 作用 |
| --- | --- |
| `schemas/task.schema.yaml` | 任务契约，`version: 1`，JSON Schema draft 2020-12 |
| `docs/evidence-format.md` | `benchmark.csv` / `candidates.jsonl` / `analysis-capabilities.json` / checkpoint / run-result |
| `workflows/kernel-optimization.yaml` | 优化流程编排定义 |
| `scripts/controlled_ssh.py` | 受控 SSH 适配器（本仓库不使用） |
| `prompts/optimize-kernel.md` | 交给驱动 agent 的提示词 |
| `knowledge/enflame/*` | Enflame 后端可复用知识卡 |

## 职责划分

| 关注点 | KDA | kernel-lab |
| --- | --- | --- |
| 任务契约的**可执行**表示 | 是（`.kernelpilot/task.yaml`） | 否 |
| 路径白名单的执行 | **事后检测 + 恢复**：运行后对 forbidden 路径做哈希比对，必要时用 checkpoint 恢复；OpenCode 下**没有**文件系统沙箱 | 否 |
| 候选实现与回滚 | 是（checkpoint） | 否 |
| 台账与跨任务检索 | 否 | 是 |
| 每轮决策与失败归档 | 部分（`runs/candidates.jsonl` 在任务工作区） | 是（跨任务、可索引） |
| 证据指针与可达性 | 否 | 是 |
| 索引与报告 | 否 | 是 |

**关于"路径白名单的强制"这句表述的修正：** 上一版这里写的是"运行时强制"，属表述过强。
KDA 自己在渲染出的提示词里写的是：

```text
OpenCode does not provide Codex's filesystem sandbox. The task contract's
`constraints.allowed_paths` and `constraints.forbidden_paths` remain binding, and
KernelPilot hashes forbidden paths and restores the best checkpoint after the run.
```

也就是说：**它是运行后的哈希比对与恢复（事后），不是操作系统级阻止写入（实时）。**
在这两个时间点之间，写入是可能发生的。任何"KDA 会阻止写测试文件"的说法都不成立。

## 为什么不共享 schema

KDA 的 `task.schema` 描述"**怎么跑**"：`execution.transport`、`environment.setup`、
`benchmark.command`、`stop.max_candidates`。这些是执行器参数。

kernel-lab 的 `task.json` 描述"**这条任务是什么、到哪一步了**"：`status`、`next_step`、
`blocked_by`、`provenance`。这些是台账字段。

硬把两者合成一个 schema，结果会是"台账里塞执行参数，执行器里塞审计字段"，两边都变差。
因此：

- 本仓库**不复制** KDA 的执行器，也**不重写** KernelPilot。
- 本仓库的 `task.json` **不是** `task.schema` 的实例，缺 `execution` / `environment` /
  `benchmark` / `stop` 等必填字段。
- **不要**在 kernel-lab 根目录运行 `kernelpilot init`。执行契约建立在独立算子工作区。

## 字段的对应关系（人工对齐，非自动转换）

| kernel-lab `task.json` | KDA `task.yaml` | 说明 |
| --- | --- | --- |
| `semantics` | `task.description` | 语义描述，KDA 更简 |
| `target.backend` / `target.device` | `target.backend` / `target.device` | 命名需人工确认（如 `enflame-gcu` ↔ `gcu`） |
| `target.language` | `target.language` | — |
| `goal.metric` / `goal.direction` | `goal.metric` / `goal.direction` | — |
| `goal.target_ratio` | `goal.relative_to_baseline` | 语义一致，字段名不同 |
| `goal.note` 里的"目标" | `goal.relative_to_baseline` 的数值 | 注意：KDA 侧写的是**目标**，不是结果；不要把契约里的目标读成测量值 |
| `paths.allowed` | `constraints.allowed_paths` | — |
| `paths.frozen` | `constraints.forbidden_paths` | kernel-lab 的 frozen 更宽（含 CI、依赖） |
| `budget.max_candidates` | `stop.max_candidates` | — |
| `budget.max_rounds` | 无直接对应 | KDA 用 `no_improvement_rounds` 等，语义不同 |
| `correctness_criteria` | `correctness.command` + 外部判据 | KDA 只存命令，判据在测试里 |
| — | `execution` / `environment` / `benchmark` / `profile` / `analysis` | **台账没有**，只在执行工作区存在 |

**结论：不能自动互转。** 需要时由人对照着写。

## KDA 证据模型 vs 本仓库证据模型（回填的真正难点）

### `verify` 实际检查什么（按源码，不按提示词概括）

入口是 `verify_evidence(workspace, task=None, final_result=None)`
（`scripts/kernelpilot.py:1352`）。它不是"只查文件在不在"，而是分四层，
**层与层之间由传入参数决定**：

| 层 | 触发条件 | 检查内容 |
| --- | --- | --- |
| A 必需文件 | 无条件 | 7 个文件必须存在且 `size > 0` |
| B 记录结构 | 无条件（文件存在时） | `candidates.jsonl` 逐行解析，必须是对象且有 `id`/`hypothesis`/`correctness`/`decision`；`id` 不得重复；`correctness ∈ {pass,fail,not_run}`；`decision ∈ {keep,revise,reject}`；`revise`/`reject` 必须带 `reason` 且 `rollback ∈ {restored_best,not_needed,failed}`；`keep` 必须 `correctness == pass`。`benchmark.csv` 必须有表头、必须含 `candidate` 与 `shape` 两列、必须至少有一行数据 |
| C 任务相关 | `task is not None` | 候选预算：`stop.max_candidates` 与实际尝试数（候选 id 去掉 `baseline`）比较；TLE 评估证据；`runs/analysis-capabilities.json` |
| D 结果一致性 | `task is not None` **且** `final_result is not None` | `final_result.best_candidate` 必须在候选记录里；该候选最后一条记录的 `correctness` 必须是 `pass`；`final_result.correctness` 必须是 `pass`；用 `evaluate_goal()` 从 `benchmark.csv` 重算目标是否达成；重算结果与 `final_result.target_reached` 必须一致 |

7 个必需文件是：

```text
docs/draft.md
docs/plan.md
docs/final-report.md
runs/workflow-state.json
runs/stage-events.jsonl
runs/candidates.jsonl
runs/benchmark.csv
```

### 两个入口的实际差异

| 入口 | 源码位置 | 传参 | 覆盖 |
| --- | --- | --- | --- |
| `kernelpilot verify`（独立命令） | `:1943-1951` | `verify_evidence(workspace, task)` | **A + B + C**，不含 D |
| `optimize` 收尾 | `:1733` | `verify_evidence(workspace, task, final_result)` | **A + B + C + D** |

也就是说：**独立跑 `verify` 不会检查"最佳候选是否通过正确性"和"目标是否真的达成"**，
那两项只在 `optimize` 收尾、手里有结构化 `final_result` 时才做。把 `verify` 的绿色
读成"这次优化的结论是对的"是错的——它连结果文件都没读。

### 两处容易高估的地方

1. **TLE 证据检查对合规契约实际不生效。** `:1374` 读的是
   `task.get("extensions", {}).get("tle", {}).get("policy")`，即**顶层** `extensions` 下的
   `.policy`；而 schema 与其余代码（`:566`、`:2000`）用的是
   `task["analysis"]["extensions"]["tle"]` 这个策略字符串。按 schema 写的契约在顶层没有
   `extensions`，取到的永远是默认值 `disabled`，该分支不会进入。
2. **即使进入了，缺文件也不会报错。** `load_tle_assessment()` 在文件不存在时返回 `None`
   而不抛异常，所以那一支只能抓到"JSON 非法 / 不是对象 / 指纹过期"，
   抓不到"根本没做 TLE 评估"。

结论：不要指望 `verify` 替你检查 TLE 证据。它查的是一组固定的产物与内部一致性。

### 边界：结构与一致性 ≠ 测量可信

上面 A–D 全部通过，只能说明：**这 7 个文件在、格式对、彼此不矛盾**。
它不能说明：

- 计时是否用了同口径（warmup / 采样 / 统计量是否可比）；
- 基线是否在同一设备、同一环境下测得；
- `benchmark.csv` 里的数字是不是真的跑出来的；
- 候选有没有偷偷改测试或 benchmark 脚本（那是 `compare_forbidden()` 的哈希比对，
  属于另一条路径，且是**运行后**的事后检测）。

本仓库的 `validate_records.py` 同样只能查"记录内部自洽"。两边都不做测量审计。

### 与 kernel-lab 的差异

kernel-lab 的 `run.json` 一个都不需要这些文件。所以两边说的"证据"不是同一个东西：

| 维度 | KDA | kernel-lab |
| --- | --- | --- |
| 单位 | 一次完整优化任务的运行目录 | 一轮一个决策 |
| 形态 | 固定路径的 7 个文件 | 任意 `evidence[]` 指针（含哈希与可达性） |
| 门禁 | A 存在性 / B 结构 / C 预算与工具证据 / D 结果一致性（按入口启用） | `validate_records.py` 检查指针与声明是否自洽 |
| 能否自动互转 | **不能** | 需要人工映射，且映射不上时必须写 `null` |

本轮的回填演练（`synthetic-kda-contract-drill`）就卡在这里：CPU 演练里这 7 个文件都不存在，
所以只映射了**命令与退出码**，`tests` 与 `performance` 全部保持 `null`。
这不是遗漏，是边界。

> 演练实录里记录的是那次运行的**原始输出**（退出码 2，只列出 7 个缺失文件）。
> 那是因为该契约把 C 层的可选检查都关了（`analysis.*` 全 `disabled`、
> `stop.max_candidates=1` 而尝试数为 0），B 层又因为没有文件而无从检查——
> 不是 `verify` 只有这一项检查。

## 尚未验证的能力

以下条目在本轮**没有**验证过，不得当作已具备：

1. `discover-tools` / `assess-tle` 的实际输出（需要后端 profile 与设备侧 profiler）。
2. `run correctness` / `run benchmark` / `run profile` 的实际行为与产物。
3. `remote` 系列与 `scripts/controlled_ssh.py` 的传输及路径约束行为（本轮不连设备、不配密钥）。
4. `checkpoint save-best` / `restore-best` 的实际回滚行为。
5. `optimize` 的编排与提示词注入（会调用模型 API，本轮禁止）。
6. `workflows/kernel-optimization.yaml` 的实际编排语义。
7. 任何 backend profile（`cuda-sm90` 是仓库内唯一一个；`gcu` / `iluvatar` 均不存在）。
8. 端到端流程（候选 → 测量 → 回填）。边界要说清，不要笼统写成"需要真实设备"：
   - 本轮**只完成了契约层演练**（契约合法 + CPU preflight 通过 + prompt/strategy/verify 能跑）；
   - `run`（correctness / benchmark / profile）、`checkpoint`、测量结果回填**尚未验证**；
   - 这些流程**可以**先用明确标为 CPU / synthetic 的样例继续检验，
     但"能跑通"这件事仍然只能由**实际执行**来证明，不能因为它在 CPU 上应该没问题就算已验证；
   - 对 S60、天数等加速卡的**正确性与性能验收**，必须在对应设备与对应环境完成。

   "未验证"不等于"不可用"；"可以进一步验证"也不等于"已支持"。

   > 口径说明：本轮演练的两份实录（`evidence/synthetic-kda-contract-drill-*.md`）
   > 里写的是当轮更简的说法（"未打通 / 需要真实设备"）。实录是**当轮观察的时间戳记录**，
   > 不改写；能力的当前口径以本节为准。

## 回填流程（形态已定，流程本身未验证）

```
独立算子工作区                      kernel-lab
  .kernelpilot/task.yaml   ──人工对齐──▶  tasks/<task_id>/task.json
  runs/benchmark.csv       ──人工转录──▶  run.performance（含口径）
  runs/candidates.jsonl    ──人工转录──▶  run.decision / run.changes
  runs/run-result.json     ──人工转录──▶  run.verification
  checkpoint 目录            ──指针────▶  run.evidence（controlled_store + 哈希）
```

"人工转录"是刻意的：自动转录会把 KDA 的判定直接变成 kernel-lab 的断言，
而两者对"什么算通过"的边界并不完全一致（KDA 有 `reference_parity_tolerance`、
`aggregation` 等本仓库没有的概念）。

## 安全约束

- 不注册 self-hosted runner，不配置服务器密钥。
- 硬件只存**逻辑环境身份**（如 `s60-a`、镜像 tag、驱动版本），不存密码、私钥、堡垒机 UUID。
- 上卡前仍需核对：获准设备、当前占用、设备映射、残留进程清理。
