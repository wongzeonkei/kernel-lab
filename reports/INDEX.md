# kernel-lab 索引

> 本文件由 `scripts/build_index.py` 从 `tasks/` 与 `experiments/` 生成，请勿手改。
> 命令：`python scripts/build_index.py`（`--check` 仅比对不写盘）。

## 统计

| 项 | 数量 |
| --- | --- |
| 任务总数 | 4 |
| 其中真实/历史任务 | 2 |
| 其中合成示例任务（不计入成果） | 2 |
| 实验记录总数 | 4 |
| 真实执行记录 | 0 |
| 历史转述记录 | 2 |
| 合成示例记录 | 2 |

## 任务总览

| 任务 | 算子 | 后端 / 卡型 | 类型 | 证据类别 | 状态 | 轮次 | 最新决策 | 正确性 | 性能 | 下一步 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `iluvatar-gather-sampler-output` | gather_sampler_output | iluvatar-corex / BI-V150 | adaptation | 历史转述 | 阻塞 | 1 | 阻塞（R1） | 未执行 | 未评估 | 补齐 gather_sampler_output 目录级 accuracy_stdout/stderr 与 --dump-output 产物；确认镜像 tag/digest 与 FlagGems-vllm 提交后再在独立算子工作区建立执行契约 |
| `s60-gla-historical` | gla-chunked-forward | enflame-gcu / S60 | optimization | 历史转述 | 计划中 | 1 | 阻塞（R1） | 未执行 | 未评估 | 导入 S60 GLA 历史报告与原始产物，回填 commit、dtype、形状、容差与测量口径；之后判断是否需要重跑基线 |

## 同一算子的多后端视图

_当前每个算子只在一个后端上有任务。索引按 operator 聚合，出现第二个后端时会自动列在此处。_

## 阻塞与停止

- `iluvatar-gather-sampler-output`：缺目录级 accuracy_stdout/stderr 与 --dump-output 产物（历史报告已确认缺失）
- `iluvatar-gather-sampler-output`：镜像 tag 与 digest 未核实
- `iluvatar-gather-sampler-output`：本轮明确不连接 BI-V150 设备
- `iluvatar-gather-sampler-output`：假设不成立：转述级别的失败证据只能定位“哪个用例失败”，无法定位失败阶段。需要目录级 stdout/stderr 与 dump 产物才能做六层初筛，故停在材料待补。
- `s60-gla-historical`：历史报告原始产物（KDA 知识卡引用的 gla-r2-attr-* 等来源）本轮不可达，未复核
- `s60-gla-historical`：本轮明确不连接 S60 设备
- `s60-gla-historical`：假设不成立：知识卡可达，但其引用的原始报告与原始产物均不可达，无法回填 commit 与测量口径。按规则停在“待导入”，不凭记忆填数字。

## 证据入口

**`iluvatar-gather-sampler-output`**

| 证据 | 来源类别 | 位置 | 类型 | 已读到 | 可达 |
| --- | --- | --- | --- | --- | --- |
| `ev-iluvatar-gso-report` | controlled_store | 本地实验目录 evidence_2026-11-27/REPORT.md（未入库，仅指针） | report_transcript | 是 | 是 |
| `ev-iluvatar-gso-joblog` | external_ref | GitHub Actions job run #144（FlagGems-vllm / BI-V150）全量日志，用户提供，未入库 | raw_log | 否 | 否 |
| `ev-iluvatar-gso-accuracy` | none | — | absent | 否 | 否 |

**`s60-gla-historical`**

| 证据 | 来源类别 | 位置 | 类型 | 已读到 | 可达 |
| --- | --- | --- | --- | --- | --- |
| `ev-s60-gla-kda-card` | controlled_store | kda@02dbebf740526f957e1be2581d3538bfab506f67:knowledge/enflame/evidence-and-measurement.md | report_transcript | 是 | 是 |
| `ev-s60-gla-original` | none | — | absent | 否 | 否 |

## 合成示例（不计入成果）

以下记录仅用于离线测试与格式演示。它们的“通过”**不代表**任何真实适配或优化成果。

| 任务 | 算子 | 后端 / 卡型 | 轮次 | 最新决策 | 正确性 | 性能 |
| --- | --- | --- | --- | --- | --- | --- |
| `synthetic-kda-contract-drill` | dryrun-toy-add | cpu / cpu | 1 | 停止 | 未执行 | 未评估 |
| `synthetic-toy-add` | toy-add | cpu / CPU | 1 | 保留 | 通过 | 验收通过 |

## 读法

- **正确性 / 性能 / 范围** 是三个独立字段，任一为“通过”都不代表其余通过。
- **CI 绿色** 只代表记录与工具检查通过，不代表任何硬件验收。
- **历史转述**标记的记录，其原始证据可能未复核，数字不作为本轮实测。
- 未执行写 `null`，不写 `0`。
