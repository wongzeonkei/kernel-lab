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

## 输出

1. 三个维度的结论 + 各自依据（命令、退出码、计数、证据 ID）。
2. **未验证项**清单：哪些是"没测"，哪些是"测了但口径不全"，哪些是"证据不可达"。
3. 与 `task.json` 的偏差：本轮是否越出预算、是否改了判据、是否动了冻结路径。

## 禁止

- 用自然语言"整体评估为通过"替代三个字段。
- 把 `speedup` 写在 `notes` 里绕过 `performance` 校验。
- 证据不可达时仍然 `accepted`。
