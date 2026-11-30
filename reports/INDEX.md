# kernel-lab 索引

> 本文件由 `scripts/build_index.py` 从 `tasks/` 与 `experiments/` 生成，请勿手改。
> 命令：`python scripts/build_index.py`（`--check` 仅比对不写盘）。

## 统计

| 项 | 数量 |
| --- | --- |
| 任务总数 | 5 |
| 其中真实/历史任务 | 3 |
| 其中合成示例任务（不计入成果） | 2 |
| 实验记录总数 | 6 |
| 真实执行记录 | 2 |
| 历史转述记录 | 2 |
| 合成示例记录 | 2 |

## 任务总览

| 任务 | 算子 | 后端 / 卡型 | 类型 | 证据类别 | 状态 | 轮次 | 最新决策 | 正确性 | 性能 | 下一步 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `iluvatar-gather-sampler-output` | gather_sampler_output | iluvatar-corex / BI-V150 | adaptation | 历史转述 | 阻塞 | 1 | 阻塞（R1） | 未执行 | 未评估 | 补齐 gather_sampler_output 目录级 accuracy_stdout/stderr 与 --dump-output 产物；确认镜像 tag/digest 与 FlagGems-vllm 提交后再在独立算子工作区建立执行契约 |
| `iluvatar-gso-corex440` | gather_sampler_output | iluvatar-corex / BI-V150 | adaptation | 真实执行 | 阻塞 | 2 | 阻塞（R2） | 未通过 | 未评估 | round 3 只做一个决策：用三条极小 kernel 路径区分「tl.load 读 float64 返回 0」与「logprobs.to(tl.float32) 降位返回 0」（负对照：直接存常量 0.0）。判别实验、决定树、预算与授权需求见同目录 plan-r3.md。修复落点优先选 src/flaggems_vllm/runtime/backend/_iluvatar/ 的 vendor override；若判定必须改公共 src/flaggems_vllm/ops/batch_shard.py，先把该文件加入本任务 paths.allowed 并写明调用方检查结论，再动手。 |
| `s60-gla-historical` | gla-chunked-forward | enflame-gcu / S60 | optimization | 历史转述 | 计划中 | 1 | 阻塞（R1） | 未执行 | 未评估 | 导入 S60 GLA 历史报告与原始产物，回填 commit、dtype、形状、容差与测量口径；之后判断是否需要重跑基线 |

## 同一算子的多后端视图

| 算子 | 后端 | 卡型 | 任务 | 状态 |
| --- | --- | --- | --- | --- |
| gather_sampler_output | iluvatar-corex | BI-V150 | `iluvatar-gather-sampler-output` | 阻塞 |
| gather_sampler_output | iluvatar-corex | BI-V150 | `iluvatar-gso-corex440` | 阻塞 |

## 阻塞与停止

- `iluvatar-gather-sampler-output`：缺目录级 accuracy_stdout/stderr 与 --dump-output 产物（历史报告已确认缺失）
- `iluvatar-gather-sampler-output`：镜像 tag 与 digest 未核实
- `iluvatar-gather-sampler-output`：本轮明确不连接 BI-V150 设备
- `iluvatar-gather-sampler-output`：本任务不再推进：corex5.0.1 转述路线已由 iluvatar-gso-corex440 接手（同一算子在 corex4.4.0 上的真机原始产物已入库，见 experiments/iluvatar-gso-corex440/）；本任务保留为历史转述位，baseline_ref、logical_env 与证据字段不改写
- `iluvatar-gather-sampler-output`：假设不成立：转述级别的失败证据只能定位“哪个用例失败”，无法定位失败阶段。需要目录级 stdout/stderr 与 dump 产物才能做六层初筛，故停在材料待补。
- `iluvatar-gso-corex440`：FP64 通道首个可见偏差已定位到候选写入 0.0（round 2），但未区分 tl.load(float64) 返回 0 与 to(tl.float32) 返回 0；区分需要额外的最小 kernel 实验，超出 round 2 的只读边界
- `iluvatar-gso-corex440`：缺 vLLM 参考实现（ModuleNotFoundError: No module named 'vllm'），REFERENCE_KERNELS 为空 ⇒ Torch Latency 全为 N/A，没有同设备 baseline，加速比无法成立
- `iluvatar-gso-corex440`：修复落点未定：算子实现 src/flaggems_vllm/ops/batch_shard.py 位于公共 ops/ 且按 vendor 自适应（_HAS_LAYOUT / libtuner），不在 _iluvatar 后端目录内；改公共文件需先登记授权与调用方检查结论
- `iluvatar-gso-corex440`：平台 FP64 支持受限（生成输入时 torch 自身告警 ATen/native/cuda/Copy.cu:412 'Limited support for torch.double'），这是旁证不是结论，是否为平台限制尚未验证
- `iluvatar-gso-corex440`：accuracy 子进程退出码为 1，来源是与本算子无关的两个模块收集失败（test_fused_matmul_reduce_scatter、test_parallel_nsa），按边界未改测试未补依赖，因此该子进程不满足 correctness=pass 的退出码条件
- `iluvatar-gso-corex440`：首个可见偏差已定位：输入回读逐位相等、独立期望与 case.expected 相等、执行前该槽位是哨兵 -123.0，而 run_candidate 之后变成 0.0，ids 通道 [23645, 6419] 正确、两块输出尾部 17 个哨兵未被破坏 —— 说明写入发生了（不是掩码未命中），写进去的是 0.0，范围收到候选的 float64 通道。但本轮只诊断不写补丁，尚未区分 tl.load(float64) 返回 0 与 to(tl.float32) 降位返回 0，故停在需要最小判别实验的边界。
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

**`iluvatar-gso-corex440`**

| 证据 | 来源类别 | 位置 | 类型 | 已读到 | 可达 |
| --- | --- | --- | --- | --- | --- |
| `ev-r18-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r18-optest-transcript.md | summary_report | 是 | 是 |
| `ev-r18-summary` | controlled_store | 受控归档 round18/summary.json（本地证据档案，未入库） | summary_report | 是 | 是 |
| `ev-r18-acc-stdout` | controlled_store | 受控归档 round18/gather_sampler_output/accuracy_stdout.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r18-acc-stderr` | controlled_store | 受控归档 round18/gather_sampler_output/accuracy_stderr.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r18-acc-result` | controlled_store | 受控归档 round18/gather_sampler_output/accuracy_result.json（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r18-perf-stdout` | controlled_store | 受控归档 round18/gather_sampler_output/performance_stdout.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r18-perf-stderr` | controlled_store | 受控归档 round18/gather_sampler_output/performance_stderr.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r18-perf-result` | controlled_store | 受控归档 round18/gather_sampler_output/performance_result.json（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r19-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r19-fp64-probe.md | summary_report | 是 | 是 |
| `ev-r19-probe-log` | controlled_store | 受控归档 round19/probe.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r19-probe-src` | controlled_store | 受控归档 round19/probe.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r19-report` | controlled_store | 受控归档 round19 诊断报告（本地证据档案，未入库） | summary_report | 是 | 是 |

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
