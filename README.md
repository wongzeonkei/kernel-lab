# kernel-lab

跨加速器算子适配与优化工作流仓库。

本仓库只做四件事：

1. **任务台账**：每个算子 / 加速器组合一条任务记录。
2. **实验记录**：每轮假设、修改、命令、测试、性能、失败与决策。
3. **证据索引**：可追溯的证据指针（原始 / 转述 / 缺失三态）。
4. **项目技能**：`lab-plan` / `lab-debug` / `lab-verify` 三个行为指导。

本仓库**不**做：算子实现、设备调度、模型调用、KDA 执行器替代品。

## 状态（第二阶段）

| 能力 | 状态 |
| --- | --- |
| 目录、格式、校验器、索引器 | 已实现并在本机与 CI 跑通 |
| 离线测试 | 已实现，见 `tests/` |
| 三个项目技能 | 文件与配置层已验证；**正文是否被 agent 加载未验证**；本轮为人工读取并应用，见 `skills/README.md` |
| KDA 契约层入口（help / init / prompt / validate / strategy / verify） | 已在**无设备 CPU** 环境实测，含两条受控失败，见 `evidence/synthetic-kda-contract-drill-dryrun-transcript.md`。`validate` 通过只证明**所写契约合法且 CPU preflight 满足预期**，不代表验证了任何加速器环境 |
| KDA 设备侧入口（discover-tools / assess-tle / run / remote / optimize） | 未执行 |
| 端到端流程（候选 → 测量 → 记录） | **未验证**：本轮只完成契约层演练；`run`、`checkpoint`、测量结果回填均未验证。这些流程可以先用明确标为 CPU/synthetic 的样例继续检验，但能否跑通仍需实际执行证明；S60、天数等加速卡的正确性与性能验收必须在对应设备与环境完成 |
| 设备执行（S60 / BI-V150 / H800） | 未接入 |

## 先分清三件事（kind / status / record_class）

每条记录有三个互不推导的维度。混用它们，就会把“任务收尾”读成“验收通过”：

| 维度 | 字段 | 取值 | 回答的问题 |
| --- | --- | --- | --- |
| 工作类型 | `kind` | `adaptation` / `optimization` / `workflow_drill` | 这条任务想做哪类事 |
| 任务进展 | `status` | `planned` / `in_progress` / `blocked` / `stopped` / `done` | 这一轮走到哪 |
| 证据来源 | `record_class` | `actual` / `historical_report` / `synthetic` | 材料是从哪来的 |

- **适配（adaptation）**：让算子在指定后端按官方入口跑对，并完成约定验收。
  验收要分别回答六个问题：环境可用、能编译启动、官方入口命中、正确性符合、测速有效、契约性能准入。
  私有 kernel 或诊断脚本通过，**不**替代官方验收。
- **优化（optimization）**：在语义与正确性约束下，相对**固定基线**取得收益。
  前提是已经验收通过；没有同卡参考基线时 `speedup` 保持 `null`，不估算。
  未达目标可以有证据地停止——那是“用证据停下”，不是“优化成功”，也不是“优化失败”。
- **流程演练（workflow_drill）**：只验工具链与执行器契约是否可用，不计入任何适配或优化成果。

`status: done` 只表示这一轮收尾。索引**不**汇总“适配成功数 / 优化成功数”，
因为现有字段不足以机器判定验收；能看的是 `verification` 的
`correctness` / `performance` / `scope` 三项，它们也互不顶替。

历史材料（别人跑的、早先跑的、只剩报告的）另建 `record_class: historical_report`
任务承载：不改写原任务的 `actual` 身份，不伪造退出码，不把“打开原件成功”写成“执行成功”。

完整规则见 `docs/workflow.md` §2.2–2.5（三独立维度、两类任务流程与衔接、转述材料怎么落账、两类填写示例）；
本轮证据的勘误与“台账编号 ↔ 原始实验轮次”映射见 `tasks/iluvatar-gso-corex440/errata.md`。

## 权威数据与派生数据

- **权威**：`tasks/<task_id>/task.json`、`experiments/<task_id>/<run_id>.json`、`evidence/`。
- **派生**：`reports/INDEX.md`、`reports/index.json` —— 只由 `scripts/build_index.py` 生成，不手改。
- **人读说明**：`docs/`、`skills/`、`README.md`。

不要在两处维护同一份数据。改记录 → 重跑索引脚本。

## 快速开始

```bash
# 1. 安装校验依赖（隔离环境）
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# .venv/bin/python -m pip install -r requirements.txt         # Linux/macOS

# 2. 校验全部记录
python scripts/validate_records.py

# 3. 重新生成索引
python scripts/build_index.py

# 4. 只检查索引是否与记录一致（CI 用，不写文件）
python scripts/build_index.py --check

# 5. 离线测试
python -m unittest discover -s tests -v
```

## 目录

```
AGENTS.md                    工程规则（人 + agent 都必须遵守）
opencode.json                项目级配置：把 skills/ 指给 OpenCode（一份正文，不复制）
docs/workflow.md             一轮实验的完整流程
docs/reuse-audit.md          第三方复用评估（KDA / Superpowers / HF kernels / Atrex）
docs/kda-integration.md      KDA 职责边界、三版本状态与实测入口
integrations/                外部系统已核实的版本与入口
schemas/                     JSON Schema（权威记录格式）
templates/                   新建记录用的模板
tasks/<task_id>/task.json    任务台账
experiments/<task_id>/       每轮实验记录
evidence/                    证据产物与索引说明
skills/                      三个项目技能
scripts/validate_records.py  记录校验器
scripts/build_index.py       索引生成器
scripts/ci_summary.py        CI 摘要输出
tests/                       离线测试
reports/                     生成的索引与报告
```

## 边界声明

- 本仓库的记录格式**不是** KDA 的 `task.schema`，不能直接喂给 KernelPilot。
- 技能是行为指导，**不是**程序级执行门；schema 检查也**不**验证自然语言结论。
- "记录校验通过"**不**等于"设备验收通过"：`validate_records.py` 查的是记录内部自洽，
  不接触任何硬件，也不复算性能。
- "冻结路径检查通过"**不**等于"实际 diff 没越界"：它只比对**记录里声明的**
  `implementation_paths`。要证明实际改动范围，得看 `git diff --stat` 与 PR 文件列表。
- KDA 的路径约束是**运行后哈希比对 + checkpoint 恢复**，不是操作系统级阻止写入；
  OpenCode 下没有文件系统沙箱。
- CI 绿色只代表记录与工具检查通过，**不**代表任何硬件验收。
- 本仓库为公开仓库：不放公司原始日志、连接信息、凭据或未授权材料。
