# round 1 实录：BI-V150 / COREX 4.4.0 上跑官方 flagos-optest（gather_sampler_output）

本文件是**脱敏转录**，不是原始日志。原始产物（7 份）留在受控归档，本仓库只存指针与 `sha256`。
主机名、设备 UUID、堡垒机标识、内网镜像仓库地址一律不出现；容器内路径用 `<FG_REPO>` / `<RUN_DIR>` 占位。

- 发生时间：2026-11-30（容器时钟为 UTC，optest `summary.json` 记 `09:55:27`；本地 +08:00 约 17:46 起跑）
- 卡型：Iluvatar BI-V150 OAM（单卡，容器内逻辑 0）
- 驱动 / 运行时：**4.4.0 / 4.4.0**（`ixsmi` 的 `IX-ML` 与 `Driver Version` 两个字段都为 4.4.0，内核模块 `iluvatar` 的 `version` 亦为 4.4.0，三者一致；未把 IX-ML 当作宿主驱动）
- 镜像：`flagos-runtime-iluvatar-corex4.4.0:2.1.2`，Id 前缀 `sha256:eef087a8`，RepoDigest 前缀 `sha256:cbb57608`
- 软件栈：python 3.12.13 / torch 2.7.1 / triton 3.6.0（FlagTree 0.6.1+iluvatar3.6）/ flag_gems 5.3.5 / flaggems_vllm 0.0.0 / numpy 1.26.4
- checkout：FlagGems-vllm `117c0534320c8501e9b099447453d8e059204320`（dirty 0）；optest `7be01746703f93517b18cd123a73263aa6b8a994`（dirty 0）

## 1. 用卡与容器（单卡映射）

```
docker create --network host --shm-size 8g \
  --device /dev/iluvatar6 --device /dev/itrctl \
  -v <DATA_ROOT>:/work -w /work --entrypoint /bin/bash <IMG> -c "sleep 5400"
priv=false  binds=<DATA_ROOT>:/work
```

**物理卡 6 → 容器逻辑 0。**容器只映射一个 `/dev/iluvatarN` 节点与 `/dev/itrctl`，运行时把它重编号为
逻辑 0；因此 `--gpus 0` 指的是**可见枚举下标**，**不是**宿主物理卡号。下一轮必须重新核对，不得把
`--gpus 0` 或 `--gpus 7` 直接当成物理卡 6 / 7。

一次（≤60 s）初始化检查，按 optest 对子进程设置的可见性环境实测：

```
env ILUVATAR_VISIBLE_DEVICES=0 CUDA_VISIBLE_DEVICES=0 python3 -c ...
count 1
uuid  <DEVICE_UUID>            ← 与物理卡 6 的 UUID 一致（脱敏）
name  Iluvatar BI-V150 OAM  mem 34359738368
op    (ones(8)+ones(8)).sum() = 16.0    ← 真实 kernel launch 成功
```

判定口径：不是只凭 `ixsmi` 有输出或 `torch.cuda.device_count()==1` 就算通过，而是**回读设备 UUID
与物理卡 6 一致 + 一个真实 kernel 算出 16.0**。通过后设 `VERIFIED_GPU=0`。

## 2. 实际命令

```
cd <FG_REPO>
RUN_DIR=$(mktemp -d /work/logs/optest_gso_corex440_XXXXXXXX)
env PYTHONPATH=/opt/flagtree:<FG_REPO>/src \
  /flagos/bin/flagos-optest <FG_REPO> \
  --ops gather_sampler_output --stages all --gpus 0 \
  --timeout 600 --dump-output --output-dir "$RUN_DIR"
```

- 唯一入口是官方 `flagos-optest`（scheduler 0.1.0），**没有**手写 pytest、没有 `--quick`、没有外部
  `--base-data`、没有删用例。
- `--stages all` 是必需的：该算子在 `operators.yaml` 里成熟度为 `alpha`，而 `--stages` 默认 `stable`；
  `--ops` 虽优先于 stage 过滤，显式 `all` 可避免空选中。启动日志 `Only 1 operators requested` 确认只调度了这一个算子。
- 总耗时 `0:09:00`（accuracy 289.7 s + benchmark 246.5 s），单任务、单卡。

## 3. accuracy 阶段

`summary.json` → `result.gather_sampler_output.accuracy`：

```
total 119   passed 99   skipped 20   failed 0   errors 0
status "Passed"   duration 289.66 s   exit_code 1   data_file accuracy_result.json
```

pytest 子进程原始汇总行：

```
= 99 passed, 35 skipped, 17522 deselected, 24 warnings, 2 errors in 282.11s =
```

**三个数不能混为一谈：**

| 口径 | 值 | 说明 |
| --- | --- | --- |
| 本算子选中集 | 119（99 passed / 20 skipped / 0 failed / 0 errors） | optest 按 `--ops` 过滤后的算子级结论 |
| 整个 pytest 子进程 | 99 passed / 35 skipped / 2 errors | 35 skipped = 采集期模块级跳过 15 + 选中集内跳过 20 |
| 子进程退出码 | 1 | 来自**与本算子无关的两个模块**的收集失败，不是本算子用例失败 |

```
ERROR collecting tests/test_fused_matmul_reduce_scatter.py
E   ImportError: cannot import name '_SymmetricMemory' from 'torch._C._distributed_c10d'
ERROR collecting tests/test_parallel_nsa.py
E   ModuleNotFoundError: No module named 'einops'
```

两项都属测量环境差异（镜像 torch 2.7.1 无 `_SymmetricMemory`；未装 `einops`）。按边界未改测试、未补依赖、未升级环境。

> 因此本轮只说「accuracy 阶段本算子 119 例 0 失败、算子级 status=Passed」，
> **不说「全部测试通过」**：子进程退出码是 1，且有 2 个其他模块的收集错误。

## 4. benchmark 阶段

pytest 子进程原始汇总行：

```
benchmark/test_batch_shard.py ..F.                                       [100%]
= 1 failed, 3 passed, 15 skipped, 404 deselected, 6 warnings, 2 errors in 239.09s =
```

首个实质失败（与 accuracy 阶段不同：这里走的是 benchmark 内置的**精确**比对）：

```
FAILED benchmark/test_batch_shard.py::test_gather_sampler_output_perf[_pack_logprobs_kernel]

benchmark/test_batch_shard.py:420: in get_input_iter
    yield from self._iter_cases(dtype, with_nans)
benchmark/test_batch_shard.py:444: in _iter_cases
    check_case(self._case)
benchmark/test_batch_shard.py:345: in check_case
    torch.testing.assert_close(output.cpu(), ref, rtol=0, atol=0, equal_nan=True)
E   AssertionError: Tensor-likes are not equal!
E   Mismatched elements: 1 / 18 (5.6%)
E   Greatest absolute difference: 0.6832231879234314 at index (0,)
E   Greatest relative difference: 1.0 at index (0,)
```

- 失败阶段：**候选计算之后的精确比对（`check_case`，`rtol=0 / atol=0`）**，不是收集、编译、链接或 launch。
- 用例：`_pack_logprobs_kernel`，`n=1 k=1 c=1`，`scenario=dense`，`dtype=torch.float64`；期望 18 个元素里 17 个是填充值 `-123.0`。
- 相对差 1.0 ⇒ 比对点上一侧为 0。round 2 已实测该侧是**候选**写了 `0.0`。
- 同一 dtype 在 accuracy 的 `test_integer_and_float_types[dtype3-…]` 是 PASSED（容差比较、形状不同），
  所以这是**只在 benchmark 精确门限下暴露的退化形状缺陷**，不是全 dtype 崩。
- 另有 2 个**其他算子**的 benchmark 模块收集失败（均缺 vLLM）：`test_megapreattention.py`、`test_scaled_int8_quant.py`。

`summary.json` → `performance`：`status "Failed"`、`exit_code 1`、`duration 246.52 s`、`speedup_source "origin"`；
`performance_counts`：`passed 0 / failed 1 / skipped 0 / error 0`（任一带内用例失败即算子失败）。

## 5. 参考基线与性能列（为什么 speedup 是 N/A）

```
vLLM batch_shard reference unavailable: ModuleNotFoundError: No module named 'vllm'
```

`REFERENCE_KERNELS` 为空 ⇒ `torch_op=None`。后果：

- accuracy 的 `test_gather_sampler_output_dataflow[...]` 共 16 例 SKIPPED（vLLM 数据流交叉校验未执行）；
- benchmark 表头 `Torch Latency / Gems Speedup` 全为 `N/A`，**没有同设备基线**；
- 有效数据只有候选自身的 kernel latency，例如 `_pack_logprobs_kernel` dense r512/c1025 ≈ **0.1328 ms**、
  ragged r31/c7 ≈ **0.0050 ms**、strided r128/c21 ≈ **0.0091 ms**（另有 bf16 / fp32 两张表，量级相同）。

这些数字**只作诊断**，不作性能验收：同轮存在一个失败用例，且日志未记录 warmup 次数、采样数与统计量，
口径不齐。因此本轮 `candidate_value`、`speedup`、`baseline_value` 全部保持 `null`，不写 0 冒充。

## 6. 证据指针（受控归档，未入库）

原始产物在 RUN_DIR；本地副本 `<CONTROLLED_STORE>/round18/`。

| evidence_id | 文件 | 字节 | sha256 |
| --- | --- | --- | --- |
| ev-r18-summary | `summary.json` | 2,209 | `c94174ff4c613e3ba59e27d4936aa5f6615edc71cf136c43a0d963daea793f7d` |
| ev-r18-acc-stdout | `gather_sampler_output/accuracy_stdout.log` | 16,496 | `bdde969d002ed381297f5d70363219520e808db262c90ac5328359bc0612cefe` |
| ev-r18-acc-stderr | `gather_sampler_output/accuracy_stderr.log` | 246 | `2b9d90c748e037a3fd9da70ed6870ae8230c60bad1dc4a125640caf12f8686bf` |
| ev-r18-acc-result | `gather_sampler_output/accuracy_result.json` | 42,787 | `90a4149e0f6dba9ecd6fe7476d66309cad043b6cc97231da006390069dfecfde` |
| ev-r18-perf-stdout | `gather_sampler_output/performance_stdout.log` | 24,839 | `c26439bda1c182eba9b3f35e1055a01a9ff233977d07d2ef2c7d90334d997a24` |
| ev-r18-perf-stderr | `gather_sampler_output/performance_stderr.log` | 254 | `3d065877c23c1c56fe052e7d69953d586c4fe37c684b315d369c2648535eada3` |
| ev-r18-perf-result | `gather_sampler_output/performance_result.json` | 300,726 | `d7d254eda82d3dbf8d952283909d03d9162bd6e2eda027f5de4a0eff89b206a5` |

## 7. 过程事件

运行中连接被对端断开一次，引导日志因此截断。处理：**未重复启动**，先确认容器内
`flagos-optest` / `pytest` 仍在运行，再以 optest 自己落盘的 `summary.json` 与 per-op 日志为准。
收尾：测试容器已删除；卡 6/7 恢复到 `68 MiB / 0 %`；无残留 optest / pytest 进程。
