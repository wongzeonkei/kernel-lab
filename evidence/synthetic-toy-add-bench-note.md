# synthetic-toy-add 基准说明（合成样例，非真实成果）

本文件是 `tasks/synthetic-toy-add` 的证据产物示例，用来演示：

- `evidence[].location_type = repo_artifact` 时，校验器会核对文件存在性与 `sha256`；
- 合成记录在索引里被单独列出，不进入真实成果统计。

## 构造的测量口径

| 项 | 值 |
| --- | --- |
| 指标 | latency |
| 单位 | ms |
| 测量范围 | kernel_only（合成定义，指单次 add 调用） |
| warmup | 5 |
| 采样 | 20 |
| 统计量 | median |
| 波动 | 未记录（合成样例故意留空，见下方说明） |

## 故意留下的缺口

本样例**没有**记录波动（std / IQR），目的有两个：

1. 演示「测量规范不完整」应该在评审中被指出来；
2. 保持 `performance` 字段在这些项上为 `null`，而不是填 `0`。

真实任务如果缺波动，应在 `performance.notes` 里说明原因，而不是编一个数字。

## 数字来源

`candidate_value = 0.982 ms`、`baseline_value = 1.000 ms` 均为**构造值**，
仅用于验证 `speedup` 与 `reduction_pct` 的算术校验：

- speedup = 1.000 / 0.982 = 1.01833
- reduction_pct = (1.000 − 0.982) / 1.000 × 100 = 1.8

任何把本文件当作真实性能证据的引用都是错误的。
