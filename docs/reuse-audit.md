# 第三方复用评估

本轮范围：**只读查阅**，不全量安装，不启用全局插件或自动钩子，不同时运行多个编排器。

评估时点：2026-11-30。下表所有 commit 都是本机实际拉取/检查到的完整哈希。

## 总览

| 项目 | 实际分支 | 完整 commit | 许可证 | 结论 |
| --- | --- | --- | --- | --- |
| KDA | `enflame` | `02dbebf740526f957e1be2581d3538bfab506f67` | Apache-2.0 + CC-BY-4.0 | **仅参考 + 记录版本**；不复制执行器 |
| Superpowers | 默认分支（`v7.0.2`） | `22f0b463e7a5e579904dd6211a520321035526f7` | MIT | **改编**三个技能的方法骨架 |
| Hugging Face kernels | 默认分支（`0.20.dev0`） | `21c45aec5e48b25a0ee4ea00199f262676a36317` | Apache-2.0 | **仅参考**技能组织方式 |
| Atrex Kernel Agent | 默认分支 | `def3d4c496358507b26498982a59ac5ac156033e` | Apache-2.0（含 NOTICE） | **仅参考**证据组织；不部署 |

克隆方式：`git clone --depth 1 --single-branch --no-recurse-submodules`（不递归子模块），
落在仓库之外的缓存目录，未进入版本库。

---

## A. KDA

- 仓库：<https://github.com/czy1101/kda>，分支 `enflame`
- commit：`02dbebf740526f957e1be2581d3538bfab506f67`（2026-11-20，"docs(enflame): refresh GLA attribution evidence hashes"）
- 使用既有本地检出，工作树干净
- 许可证：源码 Apache-2.0 / 文档·技能·素材 CC-BY-4.0（见仓库 `LICENSE`、`THIRD_PARTY_NOTICES.md`）

### 审阅文件

| 文件 | 阅读程度 |
| --- | --- |
| `AGENTS.md` | 前 80 行（核心原则、驱动说明、共享内存策略、优化循环开头） |
| `schemas/task.schema.yaml` | 全文（398 行） |
| `docs/evidence-format.md` | 全文 |
| `scripts/kernelpilot.py` | 仅 grep `argparse` 子命令定义，未全读 |
| `knowledge/enflame/evidence-and-measurement.md` | 两段（训练边界、单点 vs 累积归因、编译哈希 vs 设备代码） |
| `docs/enflame-s60-runbook.md`、`docs/shared-memory-and-resource-policy.md` | 仅确认存在 |

### 可复用内容

1. **证据门语义**：`benchmark.csv` 每行一个候选×形状，`baseline_value` 来自契约里选定的
   比较器，加速比由工具重算而不信任 agent 写的数字。→ 本仓库 `validate_records.py`
   的算术复核直接沿用这个思路。
2. **checkpoint 与回滚**：只有通过正确性与基准的候选才能替换 best，进程退出时恢复。
   → 本仓库只记录"保留/回退"决策，不实现回滚。
3. **契约与技能分离**：`task.schema.yaml` 明确"描述 WHAT，不描述 HOW"，优化手法属于 Skill。
   → 本仓库 `task.json` 与 `skills/` 同样分工。
4. **诚实停止**：`target_reached: false` 是合法结果，必须报告 `stop_reason`、剩余差距、
   是否回滚。→ 采纳为 `decision.outcome` 的 `stop` / `blocked` / `revert`。
5. **编译哈希 ≠ 设备代码**：KDA 知识卡记录 Triton cache key 变了但 GCUIR/LLIR/fatbin 字节相同。
   → 采纳为 `AGENTS.md` 第 6 条。

### 依赖

无新增运行时依赖。不安装 `kernelpilot`，不导入其模块。

### 与项目规则的冲突

| 冲突点 | 处理 |
| --- | --- |
| KDA 的 `task.schema` 必填 `execution`/`environment`/`benchmark`/`stop`，本仓库台账没有这些 | 明确分家：台账不复用执行 schema，见 `docs/kda-integration.md` |
| KDA 允许 `aggregation: any`（任一形状达标即可） | 本仓库不引入该概念；判据由 `correctness_criteria` 与任务自定 |
| KDA 的 checkpoint 会自动恢复 best | 本仓库不实现自动回滚；只记录决策，避免与执行器双写 |
| 知识卡是 CC-BY-4.0 | 本仓库未复制知识卡正文，只在 `evidence` 里放指针 + 哈希 + commit |

### 本轮决定

**仅参考 + 记录版本。** 不复制 KDA 代码，不重写 KernelPilot。

### 尚未验证

见 `integrations/kda/version.json` 的 `unverified`：未执行任何子命令、未生成 `.kernelpilot/task.yaml`、
未验证 Python 3.13/Windows 运行、未验证 backend profile。

---

## B. Superpowers

- 仓库：<https://github.com/obra/superpowers>
- commit：`22f0b463e7a5e579904dd6211a520321035526f7`（v7.0.2，2026-11-03）
- 许可证：MIT，Copyright (c) 2025 Jesse Vincent

### 审阅文件

| 文件 | 阅读程度 |
| --- | --- |
| `skills/writing-plans/SKILL.md` | 章节结构（范围检查 / 文件结构 / 任务切分 / 步骤粒度 / 自审 / 交接），未逐字全文 |
| `skills/systematic-debugging/SKILL.md` | 章节结构 + 四阶段骨架（根因调查 / 模式分析 / 假设与验证 / 实施） |
| `skills/verification-before-completion/SKILL.md` | 全文（铁律、Gate 函数、失败对照、自欺对照表） |

### 可复用内容（已改编）

| 来源 | 改编到 | 改了什么 |
| --- | --- | --- |
| `writing-plans` 的范围检查与任务切分 | `skills/lab-plan` | 把"计划文档"压成"单轮计划"；去掉多任务 DAG、文件结构、执行交接 |
| `systematic-debugging` 的四阶段 | `skills/lab-debug` | 把"根因优先"换成"六层初筛 + 竞争假设"；增加"报错名称不是责任层" |
| `verification-before-completion` 的铁律与 Gate | `skills/lab-verify` | 换成三个独立维度的字段判定；补上跨卡/算术/冻结路径的具体判据 |

### 与项目规则的冲突

| 冲突点 | 处理 |
| --- | --- |
| 仓库自带 `hooks/` 与 `index.js`，`using-superpowers` 要求启动时强制加载技能 | **不启用**：无全局插件、无自动钩子 |
| `test-driven-development` 的 red-green 强制流程 | **不采纳**：公共 `tests/` 冻结，无法为每次改动写红绿测试 |
| Skill 的 frontmatter 带 `allowed-tools`、`argument-hint` 等扩展键 | 本仓库只用 `name` + `description`，不冒充完整 schema |
| 强调"技能必须被强制注入" | 本仓库明确：技能是行为指导，不是执行门 |

署名要求：本仓库技能文件在正文首段标注来源（MIT，v7.0.2，commit），未复制其正文段落。

### 本轮决定

**改编**（三个技能）。不搬整套工作流，不引入 hooks。

---

## C. Hugging Face kernels

- 仓库：<https://github.com/huggingface/kernels>
- commit：`21c45aec5e48b25a0ee4ea00199f262676a36317`（`0.20.dev0`，2026-11-27）
- 许可证：Apache-2.0

### 审阅文件

| 路径 | 阅读程度 |
| --- | --- |
| `kernel-builder/skills/` 目录结构 | 全列出：`cpu-kernels` / `cuda-kernels` / `rocm-kernels` / `triton-kernels` / `xpu-kernels` |
| `kernel-builder/skills/triton-kernels/SKILL.md` | 前 30 行（frontmatter 表 + 适用场景 + 硬约束开头） |
| `kernel-builder/skills/triton-kernels/manifest.txt` | 全文 |
| `kernel-builder/skills/cpu-kernels/` 子结构 | 目录列表（`references/` 下 14 个 yaml/md，`scripts/` 下 7 个 py） |

### 可复用内容（仅参考）

1. **按后端拆技能目录**：一个可移植技能（triton）+ 各后端专用技能（rocm/xpu/…），
   专用技能指回可移植技能。→ 影响本仓库"通用规则放 `AGENTS.md`，后端细节留给后续任务记录"的取向。
2. **`manifest.txt` 清单**：把技能目录内的文件逐行列出，便于校验"技能是否完整"。
   → 本轮未采用（三个技能各只有一个文件），记为可选演进。
3. **frontmatter 用表格形式**写 `name`/`description`/`allowed-tools` 等。→ 未采用，
   本仓库用标准 YAML frontmatter，避免声称兼容其私有约定。

### 与项目规则的冲突

| 冲突点 | 处理 |
| --- | --- |
| 其技能面向 NVIDIA / AMD / Intel GPU，并通过 HF Hub 分发（`get_kernel`） | 与本轮 S60 / BI-V150 目标无关，**不采用**其内容 |
| `scripts/` 下的 `analyze_op.py`、`benchmark_cpu.py` 等可能自动装依赖 | 不运行、不引用 |
| 技能与 `kernel-builder` 构建系统强绑定（Rust/CMake/nix） | 本仓库不引入构建系统 |

### 本轮决定

**仅参考**组织方式。不复制 SKILL 正文，不引入其脚本或构建链。

---

## D. Atrex Kernel Agent

- 仓库：<https://github.com/alibaba/atrex-kernel-agent>
- commit：`def3d4c496358507b26498982a59ac5ac156033e`（2026-11-28，"feat(light): configure Agent and Reviewer models with startup validation"）
- 许可证：Apache-2.0（含 `NOTICE`）

### 审阅文件

| 路径 | 阅读程度 |
| --- | --- |
| `docs/measurement-records.md` | 前 60 行（生命周期、记录与身份、评估器身份与保留） |
| `docs/` 目录清单 | 全列出（23 个文档） |
| `skills/atrex-aka-light/` 结构 | 目录列表（SKILL.md / agents / examples / references / scripts） |
| `skills/atrex-aka-light/examples/native-atrex-bench-vector-add/` | 文件列表（含 `agent_problem.json`、`roofline.json`、`shapes.json`） |

### 可复用内容（仅参考）

1. **测量记录的身份与保留**：候选与评估器输入冻结后才计算 task identity；所有尝试（含
   被拒请求与不可复用探针）都保留，不做自动 GC。→ 强化本仓库"保留失败"与"历史追加保存"。
2. **"本地内容摘要 ≠ 远端已安装版本"**：评估器源码摘要参与测量身份，但**不能**据此断言
   远端包版本相同。→ 采纳为 `AGENTS.md` 的证据纪律，并体现在 `evidence.available` 的区分上。
3. **五例正确性只是采样覆盖，不是等价性证明**。→ 与 `skills/lab-verify` 的"未验证项"呼应。

### 与项目规则的冲突

| 冲突点 | 处理 |
| --- | --- |
| 自带完整 agent 运行时（`src/`、supervisor、SSH backend、dashboard、plugins） | **不部署**，本轮明确只参考 |
| 依赖模型 API 与自动评测服务 | 本轮禁止付费模型 API，禁用 |
| 有自动 winner 选择与 Pareto 前沿 | 不引入；本仓库只记决策，不做自动选拔 |

### 本轮决定

**仅参考**证据组织。不部署运行框架，不安装任何包。

---

## 冲突总表（跨项目）

| 第三方行为 | 是否进入本仓库默认流程 | 理由 |
| --- | --- | --- |
| 自动修改测试 | **否** | 公共测试冻结；改测试等于改判据 |
| 自动合并 / 自动发布 | **否** | 无人工复核的合并不可追溯 |
| 无限迭代优化循环 | **否** | `budget.max_rounds` 与 `stop_conditions` 先写死 |
| 全局插件 / 自动钩子注入 | **否** | 不修改用户全局配置 |
| 多 agent 编排器并行 | **否** | 会破坏"一轮一个决策"的归因 |
| 自动安装依赖 | **否** | 依赖固定版本、隔离环境 |
| 递归克隆子模块 | **否** | 只用 `--no-recurse-submodules` |

## 许可证与署名

| 项目 | 许可证（实测出处） | 本仓库的义务 | 是否已履行 |
| --- | --- | --- | --- |
| KDA | 双许可：源码 Apache-2.0 / 文档·技能·素材 CC-BY-4.0；`LICENSE` 首行版权主体为 **NVIDIA CORPORATION & AFFILIATES** | 未复制代码或文档正文；引用其概念时标注来源与 commit | 是：`docs/kda-integration.md`、`integrations/kda/version.json`、本文件均标注了仓库、分支与 commit |
| Superpowers | MIT（`LICENSE`：`Copyright (c) 2025 Jesse Vincent`），commit `22f0b463e7a5e579904dd6211a520321035526f7`（v7.0.2） | 三个技能正文首段标注来源、版本、commit；不复制原文段落 | 是：见下方重合度实测 |
| HF kernels | Apache-2.0 | 未复制内容；仅参考目录组织 | 是：无正文引入 |
| Atrex | Apache-2.0 + NOTICE | 未复制内容；仅参考概念 | 是：无正文引入 |

### 署名与实际复用是否一致（2026-11-30 实测）

不只"写了署名"，还要核对**署名对应的东西真的存在、且没有多抄**：

1. **被引用的技能确实存在于该 commit**：`skills/writing-plans/SKILL.md`（204 行）、
   `skills/systematic-debugging/SKILL.md`（283 行）、
   `skills/verification-before-completion/SKILL.md`（120 行）均在该 commit 下存在。
2. **没有逐段复制**：把「本仓库技能」与「对应上游技能」都做词级归一化后求最长公共词序列，
   结果分别是 **2 / 2 / 3 个词**，且内容就是上游技能自己的名字
   （`writing plans`、`systematic debugging`、`verification before completion`）。
   也就是说，除了技能名本身，没有成句的中文或英文原文重合。
3. **KDA 的版权主体与本仓库记录的仓库地址不同**：`LICENSE` 写的是 NVIDIA，
   而本仓库引用的是 `czy1101/kda` 的 `enflame` 分支（一个 fork）。
   所以署名时必须同时写"上游版权 NVIDIA"和"本仓库实际读的 fork 与 commit"，
   只写其中一个都不完整。

### 本仓库自己的许可证

本仓库目前**没有** `LICENSE` 文件。许可选择是项目所有者的决定，不由工具链代选。
在确定许可前：不复制任何第三方正文，只做概念引用与指针。
这一点**不阻塞**离线校验与流程演练。

## 尚未验证的能力

1. 四个仓库的**运行行为**：KDA 的契约层入口已在本机实测（见 `docs/kda-integration.md`），
   设备侧入口仍未验证；Superpowers / HF kernels / Atrex 只有静态阅读，运行行为未验证。
2. Superpowers 技能在真实 agent 会话中的加载与遵从度未验证。
3. HF kernels 的技能是否真能被任何 CLI 自动发现，未验证。
4. Atrex 的测量记录在真实设备上的一致性未验证。
5. KDA 的**设备侧**执行器行为完全未验证（`discover-tools` / `assess-tle` / `run` /
   `remote` / `checkpoint` / `optimize`，见 A 节）。
