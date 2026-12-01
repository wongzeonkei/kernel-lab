# kernel-lab 索引

> 本文件由 `scripts/build_index.py` 从 `tasks/` 与 `experiments/` 生成，请勿手改。
> 命令：`python scripts/build_index.py`（`--check` 仅比对不写盘）。

## 统计

| 项 | 数量 |
| --- | --- |
| 任务总数 | 6 |
| 其中实际执行任务（actual） | 1 |
| 其中历史转述任务（historical_report，不计入实际执行成果） | 3 |
| 其中合成示例任务（synthetic，不计入成果） | 2 |
| 实验记录总数 | 14 |
| 实际执行记录 | 9 |
| 历史转述记录 | 3 |
| 合成示例记录 | 2 |

这里**没有**“适配成功数”“优化成功数”两行，是刻意的：`kind`、`status`、`verification` 是三个独立维度，把 `status: done` 折算成一次成功，等于用“任务收尾”冒充“验收通过”。

## 任务总览（实际执行）

> `类型` 是工作类型：适配 = `adaptation`（能不能在指定后端跑对），优化 = `optimization`（相对固定基线能快多少），流程演练 = `workflow_drill`（只验工具链）。
> `状态` 是这一轮进展，不是验收结论；`status: done` 只表示收尾。
> `验收摘要` 三项独立，任一项成立都不代表其余成立。

| 任务 | 算子 | 后端 / 卡型 | 类型 | 证据类别 | 状态 | 轮次 | 最新决策 | 验收摘要（正确性 / 性能 / 范围） | 下一步 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `iluvatar-gso-corex440` | gather_sampler_output | iluvatar-corex / BI-V150 | 适配 | 真实执行 | 阻塞 | 9 | 阻塞（R28） | 未执行 / 未评估 / 范围内 | 当前不启动设备执行，只做已授权的方法与记录工作。round 28 已证明：在「只改 src/flaggems_vllm/runtime/backend/_iluvatar/、公共 hook 被否决」的约束下，仓库既有 SpecOpRegistrar 机制不能让官方 optest 命中 C3（两阶段测试读的是 flaggems_vllm.ops.batch_shard 的模块属性，注册器只写顶层包公开算子名）。用户已接受一条新方案：公共源码文件完全不改，仅由 Iluvatar 后端加载流程显式替换指定的一个运行时 kernel 对象；该方案尚未实际验证，适用边界见 tasks/iluvatar-gso-corex440/errata.md 的 E4。下一轮（若继续）只做一个决策：按该授权方案实施，并用官方 optest 两阶段确认是否真的命中 C3；实施前先核对编号，避免与该轨道已占用的 round29 冲突。 |

## 历史转述任务（不计入实际执行成果）

> 这些任务的原始材料由别人或早先跑出，本仓库只做转述与复核登记。它们可以有自己的结论，但**不进入**实际执行成果统计，也不能当作本轮的设备证据或性能证据。

| 任务 | 算子 | 后端 / 卡型 | 类型 | 证据类别 | 状态 | 轮次 | 最新决策 | 验收摘要（正确性 / 性能 / 范围） | 下一步 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `iluvatar-gather-sampler-output` | gather_sampler_output | iluvatar-corex / BI-V150 | 适配 | 历史转述 | 阻塞 | 1 | 阻塞（R1） | 未执行 / 未评估 / 未核对 | 补齐 gather_sampler_output 目录级 accuracy_stdout/stderr 与 --dump-output 产物；确认镜像 tag/digest 与 FlagGems-vllm 提交后再在独立算子工作区建立执行契约 |
| `iluvatar-gso-c3-offline-r25` | gather_sampler_output | iluvatar-corex / BI-V150 | 适配 | 历史转述 | 已停止 | 1 | 保留（R1） | 未执行 / 未评估 / 未核对 | 本任务已闭合：材料已完整转录为 evidence/iluvatar-gso-c3-offline-r25-model-check.md。C3 后续的设备回归、诊断覆盖与官方 optest 验收一律在 iluvatar-gso-corex440 内推进；本任务不再新增轮次。 |
| `s60-gla-historical` | gla-chunked-forward | enflame-gcu / S60 | 优化 | 历史转述 | 计划中 | 1 | 阻塞（R1） | 未执行 / 未评估 / 未核对 | 导入 S60 GLA 历史报告与原始产物，回填 commit、dtype、形状、容差与测量口径；之后判断是否需要重跑基线 |

## 同一算子的多后端视图

| 算子 | 后端 | 卡型 | 任务 | 状态 |
| --- | --- | --- | --- | --- |
| gather_sampler_output | iluvatar-corex | BI-V150 | `iluvatar-gather-sampler-output` | 阻塞 |
| gather_sampler_output | iluvatar-corex | BI-V150 | `iluvatar-gso-c3-offline-r25` | 已停止 |
| gather_sampler_output | iluvatar-corex | BI-V150 | `iluvatar-gso-corex440` | 阻塞 |

## 阻塞与停止

- `iluvatar-gather-sampler-output`：缺目录级 accuracy_stdout/stderr 与 --dump-output 产物（历史报告已确认缺失）
- `iluvatar-gather-sampler-output`：镜像 tag 与 digest 未核实
- `iluvatar-gather-sampler-output`：本轮明确不连接 BI-V150 设备
- `iluvatar-gather-sampler-output`：本任务不再推进：corex5.0.1 转述路线已由 iluvatar-gso-corex440 接手（同一算子在 corex4.4.0 上的真机原始产物已入库，见 experiments/iluvatar-gso-corex440/）；本任务保留为历史转述位，baseline_ref、logical_env 与证据字段不改写
- `iluvatar-gather-sampler-output`：假设不成立：转述级别的失败证据只能定位“哪个用例失败”，无法定位失败阶段。需要目录级 stdout/stderr 与 dump 产物才能做六层初筛，故停在材料待补。
- `iluvatar-gso-c3-offline-r25`：材料性质：round 25 全程设备进程数 0，只有 CPU 模型与期望重建的验证，没有设备读数可转录
- `iluvatar-gso-c3-offline-r25`：归属约束：run.record_class 必须与 task.record_class 一致，而 iluvatar-gso-corex440 的 record_class 是 actual；转录材料放进去就等于把转述写成观测，故独立建位
- `iluvatar-gso-c3-offline-r25`：本任务不再推进：C3 的实机执行已由 iluvatar-gso-corex440 的 round 26/27 接续（诊断覆盖补齐，未官方验收）
- `iluvatar-gso-corex440`：官方验收未完成：C3 只到「诊断覆盖补齐」——round 26 已执行覆盖 75/75、round 27 补跑 22/22，是两次独立执行，不合并成一次全量运行，也不等于官方 optest 通过；`verification.correctness` 仍是 not_run，没有 exit_code=0 的官方 pytest 子进程
- `iluvatar-gso-corex440`：分派未打通：round 28 已证明原注册机制（SpecOpRegistrar 只写顶层包公开算子名）不能完成该私有 kernel 的分派；这不等于所有后端加载方案均不可行。已获授权的新方案（公共源码不改，仅由 Iluvatar 后端加载流程显式替换一个运行时 kernel 对象）尚待实际验证，本轮不实施
- `iluvatar-gso-corex440`：缺 vLLM 参考实现（REFERENCE_KERNELS 为空、Torch Latency 全为 N/A）⇒ 没有同卡基线，speedup 保持 null；不用跨卡或 CPU 数值替代
- `iluvatar-gso-corex440`：C3 身份要两件一起写：候选工作树 HEAD 停在 C1 提交 12e1599…，C3 是未提交改动（源码 sha256 197da11f…）。只引 HEAD 会把 C3 说成已提交实现
- `iluvatar-gso-corex440`：round 27 归档的 22 个编译产物目录没有「目录 → 用例」映射，且源码身份是 C3 而不是 round 18 的公共实现；不能当作「目标用例的产物」引用
- `iluvatar-gso-corex440`：strided 的「真 FP64」覆盖已在 round 27 的 v2 造数路径上通过（int64 gather + 指针算术，输入自证与候选结果分别核对），但：① 它仍是树外诊断，不构成官方验收；② 早期把它归因为「设备 as_strided 行为」的说法已撤回（round 24 附录 B、round 25 §2.2、errata E8），真因未定性，只是不再阻塞判定
- `iluvatar-gso-corex440`：在「只能修改 src/flaggems_vllm/runtime/backend/_iluvatar/、公共 hook 已被否决」的约束下，仓库既有后端注册/分派机制不能让官方 optest 实际执行 C3，本轮不启动设备测试并交付阻塞证据。证据链（全部为实际代码依据，静态核对于 r6 工作树，≤10 分钟）：① 既有机制 = SpecOpRegistrar.apply() 的 self._globals[fn_name] = fn 唯一写法，registry 为 flaggems_vllm/__init__.py 的 globals()（顶层包命名空间），函数来源为 _iluvatar/ops 与 _iluvatar/fused 包 __init__ 的顶层函数（先例 fused_add_rms_norm 等 12 个均为公开算子级替换），无模块属性级或私有 kernel 级替换通道；② 官方 optest（7be0174，r18 实录同版本）两阶段测试均以 from flaggems_vllm.ops import batch_shard as impl（benchmark/test_batch_shard.py:16、tests/test_batch_shard.py:23）取得模块对象，全部用例经 run_candidate 的 kernel = getattr(impl, case.name)（benchmark:309）读 batch_shard 模块属性（含 r18 基线唯一 benchmark 失败用例 test_gather_sampler_output_perf[_pack_logprobs_kernel] 与 tests:342 的 impl.gather_sampler_output），无一读顶层包名字——任务书预警「仅证明包顶层函数已替换不够」精确命中，且实测连顶层包替换都不相关；③ 生产调用链 gather_sampler_output(:521)→_gather_logprobs_tensors(:426)→_pack_logprobs_kernel[grid](:453 模块全局名) 同样读 batch_shard.__globals__；④ 合规路径穷举：_iluvatar/ops 定义后端版公开算子只写顶层包名（同名不同命名空间，官方测试读模块属性不命中）、定义 _pack_logprobs_kernel 只新增顶层包名字（该名本不导出）、在 _iluvatar 内改 batch_shard 模块属性 = monkeypatch（禁止）、影子模块/sys.modules 替换/导入器修改 = 暗中替换公共模块（禁止）、yaml 配置只能跳过或调参不能注入实现。结论：要让官方 optest 命中 C3 必须改变 batch_shard 模块内部的名字绑定——即修改公共文件 ops/batch_shard.py（r27-public-hook.patch 的单点绑定，公共 hook 申请已被否决）或在导入期对公共模块做属性赋值（明令禁止）。本轮保持原样：r6 HEAD 12e1599 + C3 未提交改动（sha 197da11f…）开工/结束复核一致、公共文件零改动、r27-public-hook.patch 未应用、C1/C2/C3 与全部旧证据保留、零设备执行（fuser /dev/iluvatar6 全程无占用）。不重复申请公共文件修改、不使用无效测试制造「官方通过」。C3 停留在「诊断覆盖补齐（round26 75/75 + round27 22/22）、未官方验收」状态；唯一已知官方验收路径 = 公共侧单点绑定获解禁后按 round27 补丁文档 §4 五步执行。baseline/speedup 继续 null。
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

**`iluvatar-gso-c3-offline-r25`**

| 证据 | 来源类别 | 位置 | 类型 | 已读到 | 可达 |
| --- | --- | --- | --- | --- | --- |
| `ev-r25-transcript` | repo_artifact | evidence/iluvatar-gso-c3-offline-r25-model-check.md | report_transcript | 是 | 是 |
| `ev-r25-original` | controlled_store | 受控归档 round25/RESULT_c3_offline.md（本地证据档案，未入库） | summary_report | 是 | 是 |
| `ev-r25-model-log` | controlled_store | 受控归档 round25/c3_model.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r25-model-src` | controlled_store | 受控归档 round25/c3_model.py（本地证据档案，未入库） | raw_log | 否 | 是 |
| `ev-r25-expected-log` | controlled_store | 受控归档 round25/expected_block_r25.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r25-expected-src` | controlled_store | 受控归档 round25/expected_block_r25.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r25-strided-log` | controlled_store | 受控归档 round25/strided_plan_r25.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r25-cpu-ref` | controlled_store | 受控归档 round25/cpu_ref_f64_to_f32.py（本地证据档案，未入库；与 round24 逐字节一致） | raw_log | 否 | 是 |
| `ev-r25-c3-src` | controlled_store | 受控归档 round25/candidate/src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py（本地证据档案，未入库） | raw_log | 否 | 是 |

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
| `ev-r21-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r21-fp64-typed-read.md | summary_report | 是 | 是 |
| `ev-r21-probe-log` | controlled_store | 受控归档 round21/probe.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r21-probe-src` | controlled_store | 受控归档 round21/probe_r21.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r21-run-sh` | controlled_store | 受控归档 round21/run.sh（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r21-ir` | controlled_store | 受控归档 round21/triton_cache/（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r22-i64-bitcast-fp32.md | report_transcript | 是 | 是 |
| `ev-r22-probe-log` | controlled_store | 受控归档 round22/probe.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-probe-src` | controlled_store | 受控归档 round22/probe_r22.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-run-sh` | controlled_store | 受控归档 round22/run.sh（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-ir-k1-llir` | controlled_store | 受控归档 round22/triton_cache/NSHVUYMO3EWLIXZ3W4DQKILDA3775PPX7BMNEJYR5I2SO3UEIUGQ/k1_native_f64_load_then_bitcast.llir（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-ir-k2-llir` | controlled_store | 受控归档 round22/triton_cache/V6QFNKIJOAKYUNWSEQJDY7D5PHSQOKMOIQ7WYZALLGVSYBPQX2SQ/k2_raw_i64_load_then_bitcast.llir（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-bin-k1` | controlled_store | 受控归档 round22/triton_cache/NSHVUYMO3EWLIXZ3W4DQKILDA3775PPX7BMNEJYR5I2SO3UEIUGQ/k1_native_f64_load_then_bitcast.cubin（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-bin-k2` | controlled_store | 受控归档 round22/triton_cache/V6QFNKIJOAKYUNWSEQJDY7D5PHSQOKMOIQ7WYZALLGVSYBPQX2SQ/k2_raw_i64_load_then_bitcast.cubin（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r22-artifacts` | controlled_store | 受控归档 round22/triton_cache/（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r23-fp64-pack-candidate.md | report_transcript | 是 | 是 |
| `ev-r23-public-hook` | repo_artifact | evidence/iluvatar-gso-corex440-r23-public-hook-proposal.md | report_transcript | 是 | 是 |
| `ev-r23-candidate-diff` | controlled_store | 受控归档 round23/artifacts/candidate.diff（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-candidate-src` | controlled_store | 受控归档 round23/candidate/src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-regress-log` | controlled_store | 受控归档 round23/artifacts/regress.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-regress-src` | controlled_store | 受控归档 round23/artifacts/regress_r23_pack_fp64.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-specials-probe` | controlled_store | 受控归档 round23/artifacts/probe_r23_specials.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-diag-expect` | controlled_store | 受控归档 round23/artifacts/diag_r23_expect.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-run-sh` | controlled_store | 受控归档 round23/artifacts/run.sh（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r23-artifacts` | controlled_store | 受控归档 round23/artifacts/r23_artifacts.tgz（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r24-fp64-c2-boundary.md | report_transcript | 是 | 是 |
| `ev-r24-public-hook` | repo_artifact | evidence/iluvatar-gso-corex440-r24-public-hook-proposal.md | report_transcript | 是 | 是 |
| `ev-r24-candidate-src` | controlled_store | 受控归档 round24/candidate/src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-diff-vs-c1` | controlled_store | 受控归档 round24/c2_vs_c1.diff（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-diff-vs-base` | controlled_store | 受控归档 round24/c2_vs_base.diff（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-regress-log` | controlled_store | 受控归档 round24/regress_c2.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-regress-src` | controlled_store | 受控归档 round24/regress_c2.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-cpu-ref` | controlled_store | 受控归档 round24/cpu_ref_f64_to_f32.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-hypo-src` | controlled_store | 受控归档 round24/hypo_cpu.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-hypo-log` | controlled_store | 受控归档 round24/hypo_cpu.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r24-run-sh` | controlled_store | 受控归档 round24/run.sh（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r26-fp64-c3-regression.md | report_transcript | 是 | 是 |
| `ev-r26-regress-log` | controlled_store | 受控归档 round26/regress_c3.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-regress-src` | controlled_store | 受控归档 round26/regress_c3.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-run-sh` | controlled_store | 受控归档 round26/run.sh（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-cpu-ref` | controlled_store | 受控归档 round25/cpu_ref_f64_to_f32.py（本地证据档案，未入库；容器内 <RUN_DIR_R26>/ 副本逐字节一致） | raw_log | 是 | 是 |
| `ev-r26-diag-src` | controlled_store | 受控归档 round26/diag_w0.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-diag-out` | controlled_store | 受控归档 round26/diag_w0_output.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-aonly-out` | controlled_store | 受控归档 round26/a_only_final_output.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-devstdout` | controlled_store | 受控归档 round26/device_run_stdout.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-r6-final` | controlled_store | 受控归档 round26/r6_final_state.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-premainfo` | controlled_store | 受控归档 evidence_2026-11-27/round26_premainfo.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r26-c3-src` | controlled_store | 受控归档 round25/candidate/src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py（本地证据档案，未入库；与 r6 树装机文件逐字节一致） | raw_log | 是 | 是 |
| `ev-r27-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r27-fp64-c3-resume.md | report_transcript | 是 | 是 |
| `ev-r27-regress-src` | controlled_store | 受控归档 round27/regress_c3_resume.py（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-minimal-diff` | controlled_store | 受控归档 round27/resume_vs_r26.diff（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-run-sh` | controlled_store | 受控归档 round27/run.sh（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-premainfo` | controlled_store | 受控归档 round27/premainfo.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-aonly-out` | controlled_store | 受控归档 round27/a_only_output.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-regress-log` | controlled_store | 受控归档 round27/regress_c3_resume.log（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-devstdout` | controlled_store | 受控归档 round27/device_run_stdout.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-triton-tar` | controlled_store | 受控归档 round27/pack_triton_cache.tar.gz（本地证据档案，未入库；解包于 round27/triton_cache/） | raw_log | 是 | 是 |
| `ev-r27-cleanup` | controlled_store | 受控归档 round27/cleanup_evidence.txt（本地证据档案，未入库） | raw_log | 是 | 是 |
| `ev-r27-public-hook-final` | repo_artifact | evidence/iluvatar-gso-corex440-r27-public-hook-final.md | summary_report | 是 | 是 |
| `ev-r27-cpu-ref` | controlled_store | 受控归档 round25/cpu_ref_f64_to_f32.py（本地证据档案，未入库；容器内 <RUN_DIR_R27>/ 副本由 run_r26 复制，sha 双向核对一致） | raw_log | 是 | 是 |
| `ev-r28-transcript` | repo_artifact | evidence/iluvatar-gso-corex440-r28-dispatch-audit.md | report_transcript | 是 | 是 |
| `ev-r28-dispatch-evidence` | controlled_store | 受控归档 round28/dispatch_audit_evidence.txt（本地证据档案，未入库） | raw_log | 是 | 是 |

**`s60-gla-historical`**

| 证据 | 来源类别 | 位置 | 类型 | 已读到 | 可达 |
| --- | --- | --- | --- | --- | --- |
| `ev-s60-gla-kda-card` | controlled_store | kda@02dbebf740526f957e1be2581d3538bfab506f67:knowledge/enflame/evidence-and-measurement.md | report_transcript | 是 | 是 |
| `ev-s60-gla-original` | none | — | absent | 否 | 否 |

## 合成示例（不计入成果）

以下记录仅用于离线测试与格式演示。它们的“通过”**不代表**任何真实适配或优化成果。

| 任务 | 算子 | 后端 / 卡型 | 类型 | 轮次 | 最新决策 | 验收摘要（正确性 / 性能 / 范围） |
| --- | --- | --- | --- | --- | --- | --- |
| `synthetic-kda-contract-drill` | dryrun-toy-add | cpu / cpu | 流程演练 | 1 | 停止 | 未执行 / 未评估 / 范围内 |
| `synthetic-toy-add` | toy-add | cpu / CPU | 优化 | 1 | 保留 | 通过 / 验收通过 / 范围内 |

## 读法

- **类型 / 状态 / 证据类别** 是三个独立维度，见 `docs/workflow.md` §2.2。
  `类型` 是工作类型，`状态` 是这一轮进展，`证据类别` 是材料从哪来。
  `status: done` 只表示这一轮收尾，**不**等于适配成功、优化成功或验收通过。
- **正确性 / 性能 / 范围** 是三个独立字段，任一为“通过”都不代表其余通过。
- **优化任务未达目标**是合法收尾：可能出现 `状态 已完成` 配 `性能 未验收`。
  那表示“用证据停下”，不表示“优化成功”，也不表示“优化失败”。
- **CI 绿色** 只代表记录与工具检查通过，不代表任何硬件验收。
- **历史转述**记录的数字不是本仓库跑出来的，只作材料引用，不作本轮实测。
- **真实执行**记录也不自动等于验收通过：仍要看 `验收摘要` 三项是否齐全。
- 未执行写 `null`，不写 `0`；缺失的退出码保持未知，不补 `0`。
