# BI-V150 · COREX 4.4.0 · gather_sampler_output round18

| 记录 | 起点源码 | 环境与证据 |
| --- | --- | --- |
| [原任务与历史首轮](../experiments/iluvatar-gather-sampler-output/R-iluvatar-gso-001.json) | `72e4f51ecfac183ba30775017ecdbc8d52691286` | `historical_report`。保留原来的镜像线索、超时和证据缺口。 |
| [COREX 4.4.0 任务](../tasks/iluvatar-gather-sampler-output-corex440/task.json) · [round18 执行记录](../experiments/iluvatar-gather-sampler-output-corex440/R-iluvatar-gso-corex440-001.json) | `117c0534320c8501e9b099447453d8e059204320` | `actual`。已读原始 stdout 和机器汇总，两个测试子进程均有退出码。新任务内轮次为 1，无候选提交和补丁。 |

现有 schema 要求任务与 run 的 `record_class` 一致。COREX 4.4.0 实跑记录在关联任务中独立登记。接入工作使用现有产物，设备和算子工作区操作数均为 0。

## 运行来源

- 算子仓库为 `flagos-ai/FlagGems-vllm`。optest 为 `flagos-ai/optest@7be01746703f93517b18cd123a73263aa6b8a994`，CLI 版本为 0.1.0。版本和入口来自执行报告。运行时版本另由 `summary.json` 的 `env` 节印证。
- BI-V150 OAM，宿主驱动及容器 COREX 运行时均为 4.4.0。Python 3.12.13、PyTorch 2.7.1、Triton 3.6.0、FlagTree 0.6.1+iluvatar3.6、FlagGems 5.3.5，Ubuntu 24.04 x86_64。
- 执行报告记录镜像 `flagos-runtime-iluvatar-corex4.4.0:2.1.2`，Image ID `sha256:eef087a8beae5154096175eaf65c8fc8fee33b8d30ace659af6e0f5831538e55`，RepoDigest `sha256:cbb57608e16e6d359c4073365a62e4a4ac9bb04aac58dd107e029ec881abfd97`。镜像元数据证据来自报告。
- 执行报告记录本次仅映射物理卡 6，容器逻辑设备为 0。机器汇总记录单卡可见，optest 子进程的可见性变量取逻辑 `0`。下次需先证明连接和容器可用，检查分配与占用，再核对容器设备与宿主卡的身份对应关系。`--gpus 0` 仅适用于已确认的当前映射，`--gpus 7` 也不能用作宿主物理卡号。

实际官方命令保留参数，目录使用占位符。只调度 `gather_sampler_output`。`<FG_REPO>` 为原独立 checkout，`<RUN_DIR>` 为原受控输出目录。

```bash
env PYTHONPATH="/opt/flagtree:<FG_REPO>/src" \
  /flagos/bin/flagos-optest <FG_REPO> --ops gather_sampler_output \
  --stages all --gpus 0 --timeout 600 --dump-output --output-dir <RUN_DIR>
```

optest 总墙钟 `0:09:00`，父进程退出码缺失。`summary.json.timestamp` 为无时区的结束时间 `2026-11-30 09:55:27`。按固定版 optest 生成逻辑，用结束时间减去汇总列出的 9 分钟获得起始估计 `09:46:27`。必填的 `started_at` 采用 UTC 假定，容器原始时区和直接开始时间尚未取得。

## 结果与证据

| 阶段 | optest 算子级 | 目标算子用例 | pytest 进程 | 墙钟 |
| --- | --- | --- | --- | --- |
| Accuracy | `Passed` | 119 selected，99 passed，20 skipped，0 failed，0 errors | 退出码 `1`。全套 17,641 collected、17,522 deselected、35 skipped、2 个其他模块的收集错误 | 289.66 s（optest），282.11 s（pytest） |
| Benchmark | `Failed` | 4 selected，3 passed，1 failed | 退出码 `1`。全套 408 collected、404 deselected、15 skipped、2 个其他模块的收集错误 | 246.52 s（optest），239.09 s（pytest） |

- Accuracy 的 20 个带内跳过含 16 个 `test_gather_sampler_output_dataflow`，源码使用 `pytest.importorskip`，另有 4 个 `test_all_tuning_tiles` 仅适用 NVIDIA。全局 35 个跳过还含收集时的 15 个。`accuracy_stdout.log` 第 6、100–126、176–178 行可交叉核对。
- Accuracy 的收集错误来自 `tests/test_fused_matmul_reduce_scatter.py` 缺 `_SymmetricMemory`，以及 `tests/test_parallel_nsa.py` 缺 `einops`。Benchmark 的收集错误来自 `benchmark/test_megapreattention.py` 缺 `_SymmetricMemory`，以及 `benchmark/test_scaled_int8_quant.py` 缺 `vllm`。分别见两份 stdout 的收集 traceback。
- Benchmark 的目标失败出现在 `benchmark/test_batch_shard.py:345` 的 CPU 期望精确比对，调用路径 `_iter_cases` → `run_candidate` → `check_case`，在该行进入计时前。用例为 `_pack_logprobs_kernel`、dense、`n=k=c=1`、源 `torch.float64`、目标 `float32`。`1/18` 不一致，唯一索引 `(0,)`，绝对差 `0.6832231879234314`，相对差 `1.0`。固定用例的累计行边界为 `[0, 1]`，索引 0 是活跃输出槽。日志未打印两侧该槽的原始值。见 `performance_stdout.log` 第 34–62 行。
- `performance_stdout.log` 第 138 行报告 `No module named 'vllm'`。相应行给出 `Torch Latency: N/A` 和 `Gems Speedup: N/A`。同卡参考不可用，`baseline_value` 和 `speedup` 均为 `null`。
- 同一 stdout 第 177–182 行记录 kernel/core 模式下 `_pack_logprobs_kernel` 的 FP32 dense `n=512, k=4, c=1025` 为 **0.132846 ms**。用作定位时的候选侧观察。具体 warmup、采样数、波动和完整性能明细缺失，`performance.candidate_value` 保持 `null`。

验收结论是正确性 `fail`（目标 benchmark 预校验有失败），性能 `rejected`（benchmark 有失败且同卡基线缺失），算子改动范围 `not_checked`（既有报告记载未应用候选，原执行的独立工作树差异未取得）。本次回填的实际 diff 另按台账路径检查。

原始证据由受控归档中的 `round18/<文件名>` 解析，文件级 SHA-256 见执行记录的 `evidence[]`。原始报告用于补充执行命令、版本与设备映射，统计及异常以机器汇总和日志为准。本文件是脱敏摘要，使用独立 SHA-256。当前可读材料缺少 `accuracy_stderr.log`、`performance_stderr.log`、`accuracy_result.json`、`performance_result.json`。

## 下一轮计划 · 一个 FP64 用例

**决策问题**：有效槽的偏差在执行 `_pack_logprobs_kernel` 前就能从输入或 CPU 期望看到，还是最早在候选调用及输出回读后出现？假设是输入与独立的 CPU 预期一致，但原始候选调用后活动槽仍精确不等。任一前置对照不等即可推翻假设。

| 分层 | 状态 | 依据 |
| --- | --- | --- |
| 0 · 记录与入口 | 通过（round18 入口） | 机器汇总确认两个阶段得到结果。下一轮诊断契约尚待预检。 |
| 1 · 环境 | 通过（round18 初始化） | 已运行到断言。`Copy.cu` 的 FP64 警告提供输入拷贝对照线索。 |
| 2 · 编译 | 未检查 | 失败 trace 无编译异常。需独立检查 IR 或设备二进制才能归因。 |
| 3 · 运行时 | 未检查实际 launch 与回读 | 已到候选调用后的回读与断言。尚无单独的运行时测量。 |
| 4 · 实现 | 未检查归因 | 活动槽存在偏差。索引、mask、FP64→FP32 转换与写回均待区分。 |
| 5 · 判据 | 不通过（比对） | 精确比对失败。需检查 CPU 预期的输入与 cast，独立测量同位置的值与位型。 |
| 6 · 测量 | 未检查该 FP64 用例 | 在计时前失败。下一轮只判定正确性路径。 |

获准且预检完成后，从 `117c053` 的 `make_case` 构造同一个 dense 用例，`dtype=torch.float64`、`id_dtype=torch.int64`、`index_dtype=None`、`with_nans=False`、`seed=19`、`validate=True`。使用源树外的单次探针。沿用原案例的 CPU 随机数生成顺序，保存搬运前 FP64 名义源值、同位置设备源值回读与布局元数据。用独立 CPU `float32` 转换算出活动槽预期并与 benchmark oracle 对比。记录启动前哨兵，单次调用原 `run_candidate` 并同步，回读 `(0,)` 的值和原始位型、整数输出及 logprob 尾部的 17 个哨兵，保留完整的原精确判据结果。

以下是下一轮的诊断命令草案。在核实本次可见性变量、逻辑设备、版本和依赖后填入 `FG_REPO` 与 `PROBE`，从固定算子 checkout 运行。官方验收仍由 `/flagos/bin/flagos-optest` 执行。

```bash
timeout --kill-after=5s 180s env PYTHONPATH="/opt/flagtree:$FG_REPO/src:$FG_REPO" \
  /flagos/bin/python3 -u "$PROBE"
```

| 最小实验结果 | 后续动作 |
| --- | --- |
| 名义输入、设备回读或独立 CPU 预期在调用前出现不同 | 先沿输入构造、设备 copy 或 CPU oracle 的首个差异定位。 |
| 输入及预期一致，调用后活动槽偏离或尾部变化 | 保留原始值与输出位置。下一轮才借助实际产物区分候选实现、编译 lowering 和输出回读。 |
| 同一输入精确通过 | 记录未复现。停下核对原环境与用例身份。 |

预算为获准的一张卡、一个进程、一项固定用例，候选补丁 0、profile 0，探针不超过 180 秒，总窗口 15 分钟。发生可判别结果、新异常、连接或映射失败、或预算到期即停。超时时确认并清理本次残留进程。无需修改公共区域或扩大当前诊断范围。后续若需要改变算子实现、公共文件、依赖或设备权限，先提交依据与授权需求。交付受控目录的原始输出、退出码、输入和输出对照，随后回填决策与哈希。

## 工作流应用

本会话从 kernel-lab 的仓库文件**人工读取并应用**三项技能。`lab-plan` 用于限定单个假设、操作、预算及停止条件。`lab-debug` 用于按原始日志定位首错并设计前后对照。`lab-verify` 用于校验计数、三维结论与基线口径。KDA 仅复用文档中已有验证的契约、提示词和流程约束，`run`、`remote`、`checkpoint`、`optimize` 保持未验证。本次接入采用计划 → 执行 → 保存原始证据 → 判定 → 更新台账的顺序，执行记录回填既有 round18。
