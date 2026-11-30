# 三项技能在本轮演练中的实际应用（可复核）

本文件不是技能说明的复述，而是 **2026-11-30 这一轮实际发生的使用过程**：
每一项都给出输入、输出，以及后来被证伪或修正了什么。

被应用的对象就是 `synthetic-kda-contract-drill` 这一轮本身。

---

## 一、`lab-plan`：把范围收成一**轮**

**输入**

| 项 | 内容 |
| --- | --- |
| 任务 | 在无设备前提下，拿到 KDA 契约层门禁的可复核证据 |
| 已有证据 | 无（这是第一轮演练） |
| 约束 | 不连设备、不配密钥、不调模型 API、不改 KDA 仓库、材料留在仓库外 |

**输出（单轮计划）**

| 字段 | 内容 |
| --- | --- |
| 单轮目标 | 跑通 `help` / `init` / `prompt` / `validate` / `strategy` / `verify`，并拿到至少一条**受控失败** |
| 可证伪假设 H1 | KDA `02dbebf7` 的 `kernelpilot.py` 能在 Python 3.13.14 + PyYAML 6.0.4 上启动并渲染提示词 |
| 可证伪假设 H2 | `validate` 的 `environment.preflight` 是**真门**：期望不满足时以非零退出码拒绝，且不会退化成"跳过检查" |
| 计划操作 | `init` → 人工审查生成的契约 → 填一份 `backend: cpu` 的无设备契约 → 正例 `validate` → 构造两条反例 → `prompt` / `strategy` / `verify` |
| 预算 | 1 轮；0 次设备运行；0 次模型调用；命令数上限 8 条 |
| 停止条件 | 8 条命令跑完即停；一旦某步需要设备或模型调用，立即停并记为阻塞 |
| 交付要求 | 每条命令的退出码 + 输出摘要；机器路径脱敏；性能字段保持 `null` |
| 自审 | H1 若为假，`--help` 会直接抛 ImportError，可判定；H2 若为假，反例 `validate` 会以 0 退出，也可判定。两条都可证伪，保留 |

计划里刻意**没有**"跑 `run benchmark`"：那会执行契约中的命令，超出"契约层演练"的范围。

---

## 二、`lab-debug`：解释一条真实失败，并因此补了第 0 层

**失败现场**

```text
$ kernelpilot.py validate --workspace <DRILL_WS>/ws2
kernelpilot: mapping values are not allowed here
  in ".../ws2/.kernelpilot/task.yaml", line 41, column 54
exit=2
```

**分层初筛**

| 层 | 判定 | 依据 |
| --- | --- | --- |
| 0 契约可解析 | **不通过** | 报错是 YAML 解析错误，契约还没被读成对象 |
| 1 环境与驱动 | 通过 | `--help` 与 `init` 已在同一解释器上退出码 0 |
| 2 编译链 | 不适用 | 无 kernel 编译 |
| 3 运行时加载 | 不适用 | 无二进制加载 |
| 4 算法实现 | 不适用 | 算子未参与 |
| 5 测试与判据 | 不适用 | 未运行测试 |
| 6 测量方法 | 不适用 | 未测量 |

**已确认事实**

1. 第 41 行是 `benchmark.command`，值里含 `performed: contract-layer` 这一段。
2. 该行未加引号；YAML 把值里的 `: ` 当作映射分隔符。
3. 同文件其余行没有同类问题（`cat -A` 确认无制表符、无非 ASCII 空白）。

**竞争假设（三条，可区分）**

| 假设 | 若成立会观察到 |
| --- | --- |
| H-a 缩进用了制表符 | `cat -A` 会在该行看到 `^I` |
| H-b 引号不成对 | 该行引号计数为奇数 |
| H-c 值里有未转义的 `: ` | 删除该冒号后同一命令退出码变为 0 |

**最小判别实验**：只把 `: ` 从该值里删掉，其余一字不改，重跑同一条 `validate`。

- 结果：`exit=0`，输出 `task contract and environment: valid` → **H-c 成立，H-a/H-b 被排除**。
- 若结果仍是 2 且报错行号变化，才需要继续查引号与缩进。

**修复**：删除值内的冒号，**没有**放宽任何门禁、没有跳过 preflight。

**这条失败带来的方法修正**：原六层里没有一层能容纳"契约读不进来"。若按报错文案去查环境，
方向会完全错（会去查设备与驱动）。因此 `skills/lab-debug/SKILL.md` 与 `AGENTS.md`
本轮各加了一条 **第 0 层：契约可解析**，并写明来源就是这次演练。

---

## 三、`lab-verify`：三个独立结论 + 未验证项

| 维度 | 结论 | 依据 |
| --- | --- | --- |
| 正确性 | `not_run` | 没有运行被演练工作区的测试套件，也没有任何算子正确性主张 |
| 性能 | `not_evaluated` | 没有测量；`performance` 的所有数值字段为 `null` |
| 修改范围 | `within` | KDA checkout 的 `git status` 干净；kernel-lab 既有文件未被改写，只有新增记录与文档 |

**未验证项（必须显式列出，不能算作已具备）**

1. `discover-tools` / `assess-tle` 的实际输出（需要后端 profile 与设备侧 profiler）。
2. `run correctness` / `run benchmark` 的实际行为（会执行契约命令，本轮未做）。
3. `remote` 系列与 `controlled_ssh.py` 的路径约束行为（本轮明确不连设备）。
4. `optimize` 的编排（会调用模型 API，本轮禁止）。
5. 端到端的"候选 → 测量 → 回填"通路 —— **没打通**。
6. 任何加速器上的正确性或性能结论 —— 一条都没有。

**自欺对照（逐条自查）**

| 可能的自欺 | 本轮是否发生 |
| --- | --- |
| 把 `validate` 退出码 0 说成"环境可用/设备可用" | 没发生。它只证明契约合法 + preflight 命令在**本机 CPU** 上跑通 |
| 把 5 条契约错误的修复说成"能力提升" | 没发生。修的是自己写错的 YAML |
| 用 `backend: cpu` 的通过去暗示 GCU/CUDA 也能通过 | 没发生。反例 `validate`（命令 5）恰好证明设备期望不满足就会被拒 |
| 把 `record_class=synthetic` 的演练写进"成果" | 没发生。索引里单列"合成示例（不计入成果）" |

**范围检查的真实边界（重要）**

`scripts/validate_records.py` 的冻结路径检查，比对的是**记录里声明的**
`implementation_paths` 与任务的 `paths.allowed` / `paths.frozen`。
本轮的 `implementation_paths` 是空数组，所以这项检查**只能说明"记录没有声明越界修改"**，
**不能证明**实际工作树的 diff 没有越界。

要证明后者，必须人工看 `git diff --stat` 与 PR 的文件列表。本轮的做法是：
把 PR 的文件列表当作范围证据，并在 `docs/kda-integration.md` 里写明这条限制。
