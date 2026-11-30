# KDA 无设备演练实录（2026-11-30）

本文件是 `synthetic-kda-contract-drill` 的**证据载体**，记录一次真实执行过的
KDA（KernelPilot）契约层演练：实际命令、退出码、输出摘要与受控失败。

**范围声明**

- 全程 **CPU / 离线**：没有连接 S60、天数卡或 H800，没有配置 SSH、密钥或 self-hosted runner，
  没有发起任何模型 API 调用。
- 演练契约里 `target.backend: cpu`，**不冒充** `gcu` / `cuda`，也不复用任何加速器 profile。
- 本文件**不是**设备验收记录，不含任何正确性或性能测量结果。所有性能字段在记录里为 `null`。
- 机器绝对路径与完整日志留在仓库外；此处用 `<KDA_ROOT>`、`<DRILL_WS>`、`<WS_FAIL>` 等
  逻辑占位符替代。

## 契约怎么来的（为什么没有直接复用 KDA 的 fixture）

KDA 自带的唯一无设备契约基线是 `tests/test_kernelpilot.py` 里的 `valid_task()`：

```python
"target": {"backend": "cuda", "device": "H100"},
"correctness": {"command": "true"},
"benchmark": {"command": "true"},
```

它是一个**单元测试 fixture**，用 `command: true` 来跑通路。有两处不能照搬：

1. `backend: cuda` / `device: H100` 在本机（无 GPU、无 CUDA toolkit）是**冒充**。
   如果直接复用，`validate` 的退出码 0 会被读成"CUDA 环境可用"，这与事实相反。
   因此改成 `backend: cpu` / `device: cpu`——这是 KDA `task.schema.yaml` 允许的
   自由字符串，不是篡改 schema。
2. `command: true` 会让 `validate` 的 preflight 变成"永远通过"，等于把门禁调空。
   本轮改用一条**真实执行并带断言**的 preflight：
   `python -c "...print('dryrun-preflight', platform.system(), ...)"` 配
   `expect_stdout_contains: dryrun-preflight`，再用命令 5 的反例证明这个断言真的会拦。

也就是说：复用的是 **fixture 的字段形状**（KDA 认为一个合法契约最小要有哪些键），
不是它的**取值**。取值必须与本机事实一致，否则就是伪造环境身份。

## 环境

| 项 | 值 |
| --- | --- |
| KDA 版本 | `02dbebf740526f957e1be2581d3538bfab506f67`（分支 `enflame`，已评估固定版本） |
| Python | 3.13.14（独立虚拟环境，仓库外） |
| PyYAML | 6.0.4 |
| OpenCode | v2.2.7 |
| 宿主 | Windows（Git Bash 提供 `bash`） |

## 命令与结果

`<KDA_ROOT>/scripts` 为工作目录，`<DRILL_WS>` 为仓库外临时工作区。

| # | 命令 | 退出码 | 结论 |
| --- | --- | --- | --- |
| 1 | `kernelpilot.py --help` | 0 | 11 个子命令：`init` `prompt` `validate` `strategy` `discover-tools` `assess-tle` `run` `remote` `checkpoint` `verify` `optimize` |
| 2 | `kernelpilot.py init <DRILL_WS>/ws1 --agent auto` | 0 | 生成 `.kernelpilot/task.yaml` + `AGENTS.md`；`task.yaml` 为**未填写的模板**（141 行，含 `<placeholder>`） |
| 3 | `kernelpilot.py validate --workspace <DRILL_WS>/ws1` | 2 | 受控失败：模板占位符导致 5 条契约错误（见下） |
| 4 | `kernelpilot.py validate --workspace <DRILL_WS>/ws2` | 0 | `task contract and environment: valid` —— 契约合法**且** preflight 实际执行通过 |
| 5 | `kernelpilot.py validate --workspace <WS_FAIL>` | 2 | 受控失败：preflight 真的被执行，输出 `dryrun-preflight Windows AMD64 3`，与期望字符串不符被拒 |
| 6 | `kernelpilot.py prompt --workspace <DRILL_WS>/ws2 --agent opencode` | 0 | 渲染出 42 行提示词，无模型调用 |
| 7 | `kernelpilot.py strategy --workspace <DRILL_WS>/ws2` | 0 | `route: benchmark_only`、`backend_profile: null`、`selected_profiler: null` |
| 8 | `kernelpilot.py verify --workspace <DRILL_WS>/ws2` | 2 | 证据门拒绝：缺少 7 个 KDA 约定的证据文件 |

### 命令 3 的完整错误输出

```text
kernelpilot: invalid task contract:
- task contract still contains <placeholder> values
- execution.workspace must be an absolute POSIX path for ssh transport
- goal.aggregation must be sum_ratio, mean_ratio, geomean_ratio, all, or any
- unknown target.profile: <backend-profile-id>
- implementation.path must appear in constraints.allowed_paths
```

值得记录的行为：`validate_task()` 累积**全部**契约错误后一次性抛出，
并且在抛错前**没有**执行 `environment.preflight`。契约不合法时环境命令不会跑，
这是 fail-closed，不是 fail-open。

### 命令 5 的完整错误输出

```text
kernelpilot: environment preflight output did not contain 'gcu300-device-present-EXPECTED-BUT-ABSENT':
dryrun-preflight Windows AMD64 3
```

这一条是本轮最关键的反向证据：preflight 命令**确实被执行**（回显了宿主平台与 Python 主版本），
并以退出码 2 拒绝。也就是说 `validate` 是真门，不是空过。我们之所以能得到退出码 0，
是因为把契约写成了 `backend: cpu` 并给了 CPU 上可达的期望值，**不是**绕过了设备检查。

### 命令 6 摘录（提示词中与"路径约束性质"直接相关的原文）

```text
OpenCode does not provide Codex's filesystem sandbox. The task contract's
`constraints.allowed_paths` and `constraints.forbidden_paths` remain binding, and
KernelPilot hashes forbidden paths and restores the best checkpoint after the run.
```

这段是 KDA **自己**的表述：OpenCode 下没有文件系统沙箱，路径约束靠
"哈希 forbidden 路径 + 运行后恢复 checkpoint"执行。因此它**不是**操作系统级的写入阻止，
本仓库此前把它写成"运行时强制"属表述过强，本轮已修正（见 `docs/kda-integration.md`）。

### 命令 7 的输出（节选）

```json
{
  "backend_profile": null,
  "route": "benchmark_only",
  "tool_discovery_policy": "disabled",
  "tool_discovery_status": "not_run",
  "selected_profiler": null,
  "profilers": [],
  "ai_profile_fallback": false
}
```

CPU 契约没有后端 profile，策略如实退化为"只跑 benchmark"，没有凭空挑一个 profiler。

### 命令 8 的完整错误输出

```text
kernelpilot: invalid evidence:
- missing or empty evidence file: docs/draft.md
- missing or empty evidence file: docs/plan.md
- missing or empty evidence file: docs/final-report.md
- missing or empty evidence file: runs/workflow-state.json
- missing or empty evidence file: runs/stage-events.jsonl
- missing or empty evidence file: runs/candidates.jsonl
- missing or empty evidence file: runs/benchmark.csv
```

这 7 个文件是 KDA 的证据模型边界。kernel-lab 的 `run.json` 一个都不需要，
两边的"证据"不是同一个概念——这是回填记录里必须写明的映射差异，不能凭空填值。

## 未完成的部分（明确的阻塞，不是省略）

| 项 | 状态 | 原因 |
| --- | --- | --- |
| `discover-tools` 实际输出 | 未执行 | 需要真实后端 profile 与设备侧 profiler；CPU 契约下策略已 disabled |
| `assess-tle` 实际输出 | 未执行 | 需要 TLE Wiki 与设备；本契约 `extensions.tle: disabled` |
| `run correctness` / `run benchmark` | 未执行 | 会执行契约中的命令；本轮只验证契约与环境入口，不启动写入/测量 |
| `remote` 系列 | 未执行 | 明确不连设备、不配密钥 |
| `optimize` | 未执行 | 会调用模型 API，本轮明确禁止 |
| 端到端一次"候选→测量→回填" | **未打通** | 需要真实设备与真实算子；CPU 契约下无性能可测 |

因此本轮**没有**端到端无设备通路。可执行的部分（help / init / prompt / validate /
strategy / verify 与两类受控失败）已完成并留证，其余如实记为阻塞。
