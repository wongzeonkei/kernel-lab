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

`kernelpilot verify` 要求 7 个证据文件，缺一即退出码 2：

```text
docs/draft.md
docs/plan.md
docs/final-report.md
runs/workflow-state.json
runs/stage-events.jsonl
runs/candidates.jsonl
runs/benchmark.csv
```

kernel-lab 的 `run.json` 一个都不需要。所以两边说的"证据"不是同一个东西：

| 维度 | KDA | kernel-lab |
| --- | --- | --- |
| 单位 | 一次完整优化任务的运行目录 | 一轮一个决策 |
| 形态 | 固定路径的 7 个文件 | 任意 `evidence[]` 指针（含哈希与可达性） |
| 门禁 | `verify` 检查文件存在且非空 | `validate_records.py` 检查指针与声明是否自洽 |
| 能否自动互转 | **不能** | 需要人工映射，且映射不上时必须写 `null` |

本轮的回填演练（`synthetic-kda-contract-drill`）就卡在这里：CPU 演练里这 7 个文件都不存在，
所以只映射了**命令与退出码**，`tests` 与 `performance` 全部保持 `null`。
这不是遗漏，是边界。

## 尚未验证的能力

以下条目在本轮**没有**验证过，不得当作已具备：

1. `discover-tools` / `assess-tle` 的实际输出（需要后端 profile 与设备侧 profiler）。
2. `run correctness` / `run benchmark` / `run profile` 的实际行为与产物。
3. `remote` 系列与 `scripts/controlled_ssh.py` 的传输及路径约束行为（本轮不连设备、不配密钥）。
4. `checkpoint save-best` / `restore-best` 的实际回滚行为。
5. `optimize` 的编排与提示词注入（会调用模型 API，本轮禁止）。
6. `workflows/kernel-optimization.yaml` 的实际编排语义。
7. 任何 backend profile（`cuda-sm90` 是仓库内唯一一个；`gcu` / `iluvatar` 均不存在）。
8. 端到端的"候选 → 测量 → 回填"通路 —— **没打通**。

## 回填流程（形态已定，通路未打通）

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
