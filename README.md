# kernel-lab

跨加速器算子适配与优化工作流仓库。

本仓库只做四件事：

1. **任务台账**：每个算子 / 加速器组合一条任务记录。
2. **实验记录**：每轮假设、修改、命令、测试、性能、失败与决策。
3. **证据索引**：可追溯的证据指针（原始 / 转述 / 缺失三态）。
4. **项目技能**：`lab-plan` / `lab-debug` / `lab-verify` 三个行为指导。

本仓库**不**做：算子实现、设备调度、模型调用、KDA 执行器替代品。

## 状态（第一阶段）

| 能力 | 状态 |
| --- | --- |
| 目录、格式、校验器、索引器 | 已实现并在本机与 CI 跑通 |
| 离线测试 | 已实现，见 `tests/` |
| 三个项目技能 | 静态有效；**未**在真实 agent 会话中加载使用 |
| 设备执行（S60 / BI-V150 / H800） | 未接入 |
| KDA 执行器集成 | 仅记录已核实版本与入口，未运行 |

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
docs/workflow.md             一轮实验的完整流程
docs/reuse-audit.md          第三方复用评估（KDA / Superpowers / HF kernels / Atrex）
docs/kda-integration.md      KDA 职责边界与集成现状
integrations/                外部系统已核实的版本与入口
schemas/                     JSON Schema（权威记录格式）
templates/                   新建记录用的模板
tasks/<task_id>/task.json    任务台账
experiments/<task_id>/       每轮实验记录
evidence/                    证据产物与索引说明
skills/                      三个项目技能
scripts/validate_records.py  记录校验器
scripts/build_index.py       索引生成器
tests/                       离线测试
reports/                     生成的索引与报告
```

## 边界声明

- 本仓库的记录格式**不是** KDA 的 `task.schema`，不能直接喂给 KernelPilot。
- 技能是行为指导，**不是**程序级执行门；schema 检查也**不**验证自然语言结论。
- CI 绿色只代表记录与工具检查通过，**不**代表任何硬件验收。
- 本仓库为公开仓库：不放公司原始日志、连接信息、凭据或未授权材料。
