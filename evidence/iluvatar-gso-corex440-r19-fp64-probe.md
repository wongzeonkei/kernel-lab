# round 2 实录：`_pack_logprobs_kernel` FP64 / n=k=c=1 / dense 首错定位

本文件是**脱敏转录**。原始 `probe.log` 留在受控归档，本仓库只存指针与 `sha256`。
主机名、设备 UUID、堡垒机标识一律不出现。

- 发生时间：2026-11-30（容器时钟 UTC `10:13:32`；本地 +08:00 约 18:13）
- 环境与 round 1 完全一致：同一镜像（Id 前缀 `sha256:eef087a8`）、同一 FlagGems-vllm checkout
  `117c0534320c8501e9b099447453d8e059204320`（dirty 0）、同一张 BI-V150（物理卡映射进容器后为逻辑 0）
- 本轮目标：**只诊断，不写补丁**。回答「n=k=c=1、dense 的 FP64 输入在哪一步首次出现可见偏差」
- 边界：一个设备进程、一个 FP64 用例、`run_candidate` 只调 1 次；不重跑 FP32/全量 optest/benchmark、不装 vLLM、不追加 IR 实验

## 1. 实际命令

```
FG_REPO=<FG_REPO>
timeout --kill-after=5s 180s \
  env PYTHONPATH="/opt/flagtree:$FG_REPO/src:$FG_REPO" \
  /flagos/bin/python3 -u <PROBE_DIR>/probe.py
```

`PROBE_RC=0`（由 `run.sh` 的 `${PIPESTATUS[0]}` 回显；未落盘到 `probe.log`），wall time < 60 s。

镜像未装 pytest 且本轮禁止改依赖，故探针在**内存中**注入 `pytest` 占位模块（`sys.modules`，
不写文件、不装包、不改环境），使 `benchmark/conftest.py` 的 `@pytest.hookimpl(hookwrapper=True)`
可用；`make_case` / `run_candidate` 的调用路径未被改变。

固定调用参数：

```
make_case("_pack_logprobs_kernel", 1, 1, 1, "dense",
          dtype=torch.float64, id_dtype=torch.int64, index_dtype=None,
          with_nans=False, seed=19, validate=True)
```

## 2. 用例与选中配置

```
name _pack_logprobs_kernel  n 1  k 1  c 1  scenario dense
BLOCK_SIZE 1 | PACK_RANK False（c < block <= 32 → 1 < 1 为 False） | USE_LAYOUT False（非 nvidia vendor）
NUM_REQS 1 | grid (1, 1) | cu [0, 1]（int32）| src_width 1
ids       int64    (1,2) stride (2,1) arg_stride 2
probs     float32  (1,1) stride (1,1) arg_stride 1   ← 输出，存储 18 个元素
src_ids   int64    (1,1)
src_probs float64  (1,1)                              ← 输入 logprob
rank      int64    (1,)
best_config N/A（autotune 未留下可读配置；未为取配置重编或重跑）
REFERENCE_KERNELS 0 — vLLM batch_shard reference unavailable: No module named 'vllm'
```

## 3. 四组取值（原文）

```
[1] cpu_pre_upload   src_ids=[23645]  src_probs_f64=-0.6832231879234314
                     src_probs_as_f32=-0.6832231879234314  rank=[6419]
[1] device_readback  args[6][0]=-0.6832231879234314  dtype=torch.float64
                     args[4][0]=23645  args[8][0]=6419
[1] upload_equal     probs=True ids=True rank=True

[2] indep_expected   probs[:3]=[-0.6832231879234314, -123.0, -123.0]  tail_uniq=[-123.0]
[2] indep_expected   ids[:3]=[23645, 6419, -123]                     tail_uniq=[-123]
[2] case.expected    probs[0]=-0.6832231879234314  ids[0:2]=[23645, 6419]  len 18 / 19
[2] expected_equal_indep  probs=True ids=True
[2] output_initial   probs[0]=-123.0  ids[0:2]=[-123, -123]

[3] after_candidate  outputs[1][0]=0.0
[3] after_candidate  outputs[0][0:2]=[23645, 6419]
[3] sentinels        probs tail uniq=[-123.0]  n=17
[3] sentinels        ids   tail uniq=[-123]    n=17
[3] diff             probs_nonzero_idx=[0]  ids_nonzero_idx=[]

[V] first_visible_diff  input_none | expected_ok True | candidate_out 0.0
```

独立期望按固定源码的 CPU 随机顺序重建（`randint(src_ids) → randn(src_probs) → randint(rank)`，seed=19），
与 `case.expected` 逐元素相等（`torch.equal` 为 True）。

## 4. 分段排除

| 环节 | 观测 | 结论 |
| --- | --- | --- |
| 数据构造 + H2D 拷贝 | `src_probs[0,0]` 设备回读与 CPU 值逐位相等，dtype 仍是 `float64`；ids/rank 亦相等 | **排除**。差异不在构造或上传链路 |
| 期望构造（含 CPU 侧 FP64→FP32） | 独立重建的期望 == `case.expected` | **排除**。参考侧没有把值算错或转成 0 |
| 掩码未命中 | 执行前该槽位是哨兵 `-123.0`，执行后变成 `0.0`；两块输出存储尾部 17 个哨兵都未被破坏 | **排除**。槽位**确实被写过**，不是 `dst_mask` 未命中、也不是 `pos < cu[1]-cu[0]` 分支未进 |
| 候选写出 | ids 通道 `[23645, 6419]` 完全正确，只有 logprob 通道是 `0.0` | 范围收到候选 kernel 的 **float64 通道** |

对应的两行源码：

```python
logprobs = tl.load(src_logprobs_ptr + src * src_logprobs_stride + cols,
                   mask=src_mask, other=float("-inf"))
...
tl.store(send_logprobs_ptr + dst * send_logprobs_stride + cols,
         logprobs.to(tl.float32), mask=dst_mask)
```

## 5. 本轮没有证明的部分（必须与结论分开读）

**尚未区分**是 `tl.load` 读 `float64` 返回了 `0`，还是 `logprobs.to(tl.float32)` 降位返回了 `0`——
两者在本用例上产生**同一个观测值**。区分需要额外的最小 kernel 实验（分别把 load 结果直接
store 到 f64 输出、以及 cast 后再 store），已超出本轮「只诊断、只读调用 `make_case`/`run_candidate`」的边界。

同样**不能**据此断言：编译器缺陷、平台不支持 float64、mask 写错、或者「哪一侧写了零」的绝对值/相对误差推理。
`|0 - (-0.6832)| = 0.6832`、`rel = 1.0` 只能说明比对点一侧为 0，本轮是靠**输出初值哨兵 + 回读**确定是候选侧。

旁证（不作根因）：生成输入时 PyTorch 自身发出
`UserWarning: Limited support for torch.double is provided currently ... contact Iluvatar application engineers`
（`ATen/native/cuda/Copy.cu:412`），与「该平台 FP64 支持受限」一致。

## 6. 与 round 1 首错的对应

round 1 报 `1 failed, 3 passed`，失败用例正是本用例；`abs diff 0.6832231879234314`、`rel 1.0`
与本次 `expected=-0.6832231879234314, actual=0.0` 完全吻合。FP16/BF16/FP32 三个 dtype 在 round 1 全部通过，
故缺陷只在 FP64 通道。

## 7. 证据指针（受控归档，未入库）

| evidence_id | 文件 | 字节 | sha256 |
| --- | --- | --- | --- |
| ev-r19-probe-log | `probe.log` | 3,272 | `69e3c13eff635e0f2abb8307c6135448da324094e382a462bd446ca71d654d54` |
| ev-r19-probe-src | `probe.py` | 7,005 | `3a10633c5b03fa2f4aa37c38216cf2664e50807b8f10bb74c2642ddf63b3bda3` |
| ev-r19-report | 本轮诊断报告（Markdown） | 6,531 | `b329c15fa2c14bc3eed6a1c770b4680fb183065bd6294beb259380bde26dd9ba` |

本地副本：`<CONTROLLED_STORE>/round19/`。收尾：探针容器已删除；卡 6/7 回到 `68 MiB / 0 %`；无残留进程。
