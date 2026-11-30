# KDA 集成：职责边界与现状

## 一句话

KDA 负责**执行**（契约、路径约束、回滚、证据门），kernel-lab 负责**记录**（台账、实验、索引）。
两者通过"同一个任务在两个地方各有一份合法表示"对接，**不共享 schema**。

## 已核实的版本

| 项 | 值 |
| --- | --- |
| 仓库 | `https://github.com/czy1101/kda` |
| 分支 | `enflame` |
| commit | `02dbebf740526f957e1be2581d3538bfab506f67` |
| 日期 | 2026-11-20T00:53:13+08:00 |
| 提交标题 | `docs(enflame): refresh GLA attribution evidence hashes` |
| 工作树 | 干净（`git status` 无输出） |
| 许可证 | Apache-2.0（源码）+ CC-BY-4.0（文档/技能/素材） |

机器可读副本：`integrations/kda/version.json`。原始核实记录见 `docs/reuse-audit.md`。

## 已核实的入口

```text
python scripts/kernelpilot.py <subcommand>
```

子命令（从源码 `argparse` 定义实测提取，**未执行**）：

`init`、`prompt`、`validate`、`strategy`、`discover-tools`、`assess-tle`、
`run`、`remote`、`checkpoint`、`verify`、`optimize`

关键文件：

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
| 路径白名单的运行时强制 | 是（forbidden hash、checkpoint restore） | 否（只在记录层校验） |
| 候选实现与回滚 | 是 | 否 |
| 台账与跨任务检索 | 否 | 是 |
| 每轮决策与失败归档 | 部分（candidates.jsonl 在任务工作区） | 是（跨任务、可索引） |
| 证据指针与可达性 | 否 | 是 |
| 索引与报告 | 否 | 是 |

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
| `paths.allowed` | `constraints.allowed_paths` | — |
| `paths.frozen` | `constraints.forbidden_paths` | kernel-lab 的 frozen 更宽（含 CI、依赖） |
| `budget.max_candidates` | `stop.max_candidates` | — |
| `budget.max_rounds` | 无直接对应 | KDA 用 `no_improvement_rounds` 等，语义不同 |
| `correctness_criteria` | `correctness.command` + 外部判据 | KDA 只存命令，判据在测试里 |
| — | `execution` / `environment` / `benchmark` / `profile` / `analysis` | **台账没有**，只在执行工作区存在 |

**结论：不能自动互转。** 需要时由人对照着写，并在 `docs/workflow.md` 记录映射差异。

## 尚未验证的能力

以下条目在本轮**没有**验证过，不得当作已具备：

1. `kernelpilot.py` 在 Python 3.13 / Windows 上能否运行。
2. `init` 生成的工作区结构，以及它是否接受本仓库的字段命名。
3. `discover-tools` / `assess-tle` 在 Enflame S60 与 Iluvatar BI-V150 上的实际输出。
4. `controlled_ssh.py` 的传输与路径约束行为（本轮明确不连设备、不配密钥）。
5. `workflows/kernel-optimization.yaml` 的编排语义。
6. KDA run 结果回填到 kernel-lab `run.json` 的映射（字段、精度、口径）。

## 回填流程（下一阶段，未启用）

目标形态：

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
