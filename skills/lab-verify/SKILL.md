---
name: lab-verify
description: 用在收尾阶段，用实际证据给出正确性、性能、修改范围三个独立结论，并列出未验证项；没有实际证据支持时不得写通过。
---

# lab-verify — 收尾验收

> 方法来源：Superpowers `verification-before-completion`（MIT，v7.0.2，commit 22f0b46）的
> 「证据先于断言」铁律与自欺对照表，按 kernel-lab 的「四状态不可互换」改写。

## 铁律

```
没有本轮新鲜证据，就不许说"通过"。
```

"应该是好了"、"上次跑过"、"看起来没问题" —— 都不是证据。

## 三个独立结论

**不要合成一个 `pass`。** 分别判定：

| 维度 | 取值 | 判据 |
| --- | --- | --- |
| 正确性 `verification.correctness` | `pass` / `fail` / `not_run` | 有 `role=correctness` 且 `exit_code=0` 的命令，且 `tests.failed=0`、`tests.errors=0`、`tests.passed>0`、`collected` 非 null |
| 性能 `verification.performance` | `accepted` / `rejected` / `not_evaluated` | 有 `role=benchmark` 且 `exit_code=0`；`baseline_available=true`；口径齐全（范围/单位/warmup/采样/统计量）；**同设备**基线 |
| 范围 `verification.scope` | `within` / `exceeded` / `not_checked` | 实际改动路径全部在 `paths.allowed` 内，未触碰 `paths.frozen`（或已有授权） |

四状态不可互换：**正确性通过 ≠ 性能验收 ≠ CI 通过 ≠ PR 合并**。

## 按任务类型补齐验收问题

三个字段的填法对所有任务一样，但**要回答的问题**取决于 `kind`：

| `kind` | 收尾必须逐个回答 | 不能用来代替的 |
| --- | --- | --- |
| `adaptation` | ① 环境是否可用 ② 能否编译启动 ③ 官方入口是否命中的实现 ④ 正确性是否符合 ⑤ 测速是否有效 ⑥ 是否满足契约性能准入 | 私有 kernel 的自写诊断通过；诊断覆盖在已执行范围内全过 |
| `optimization` | ① 基线是否为已验证版本 ② 基线身份/输入/配置是否固定 ③ 候选是否正确 ④ 同条件 A/B 是否成立 ⑤ 波动与退化是否检查 ⑥ 是否达到目标比值 | 「比之前快」的体感；跨设备或跨口径的数字；只写平均值 |
| `workflow_drill` | 执行器契约与工具链是否可用 | 任何适配或优化成果 |

**未达目标也可以正确收尾**：`decision.outcome: stop` + 写清「为什么这条路走不通」+ 保留原始样本，
是有证据的结果。但**不能**把「任务结束」写成「优化成功」——
`status: done` 与 `performance: accepted` 是两个字段，前者只说明这条任务收了尾。

## 检查清单

1. **计数自洽**：`passed + failed + skipped + errors == collected`。
2. **未执行不许写通过**：`collected=null` 时只能 `not_run`。
3. **实测要有命令**：有性能数字就必须有 benchmark 命令与退出码。
4. **实测要有证据**：至少一条 `read=true` 且 `available=true` 的证据。
5. **跨卡不算 A/B**：`baseline_device != candidate_device` 时不得给加速比。
6. **算术复核**：`speedup` 与 `reduction_pct` 必须能从基线与候选值重算出来。
7. **冻结路径**：动过就必须有授权引用，否则本轮无效。
8. **分类正确**：`actual` / `historical_report` / `synthetic` 不能互相顶替。

## 自欺对照表

| 说法 | 现实 |
| --- | --- |
| "测试应该能过" | 没跑就是没跑 |
| "和上次一样" | 本轮没有证据 |
| "CI 绿了" | CI 不跑硬件，也不验证结论 |
| "加速比 1.02，很明显" | 波动没写，同设备没确认 |
| "范围没超" | 你核过 `git diff` 的每个路径吗 |
| "历史报告说通过了" | 那是转述，标 `historical_report` 且不得写性能验收通过 |
| "合成 fixture 过了" | fixture 成功不是适配成功 |
| "我的诊断 N/N 全过" | 自写检查不是官方入口；命中与判据都要单独证明 |
| "任务 done 了" | `status` 只描述进展，不描述结果；成功要看 `verification` 三个字段 |
| "优化任务收尾了，所以优化成功" | 未达目标可以有证据停止：`done` + `performance: rejected` 是正常结局 |

## 输出

1. 三个维度的结论 + 各自依据（命令、退出码、计数、证据 ID）。
2. **未验证项**清单：哪些是"没测"，哪些是"测了但口径不全"，哪些是"证据不可达"。
3. 与 `task.json` 的偏差：本轮是否越出预算、是否改了判据、是否动了冻结路径。

## 禁止

- 用自然语言"整体评估为通过"替代三个字段。
- 把 `speedup` 写在 `notes` 里绕过 `performance` 校验。
- 证据不可达时仍然 `accepted`。
