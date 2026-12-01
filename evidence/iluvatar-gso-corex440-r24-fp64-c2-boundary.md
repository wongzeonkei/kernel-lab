# round 24 — FP64 候选 C2：整数域分类特殊值 + 真实参数定位，与一次有界回归

本轮只回答一个问题：**把 round 23 的候选 C1 修订成 C2 之后，它能否正确处理 FP64
特殊值（±0 / ±Inf / NaN）与有限值边界，并保留正常调用与调优契约？**

答案分两半，先写在最前面：

> **特殊值这一半成立，有限值这一半不成立。**
> C2 在 `n=k=c=1`（round 23 的原始失败形状）上对 `-0 / +Inf / -Inf / NaN` /
> `0xBFE5DCF6E0000000` 全部逐位正确，正常入口与显式 `jit_function` 入口都通，
> 调优器仍在工作（`best=` 参数被真实选择并应用），f16/bf16/f32 委托与公共实现逐位相同。
> 但有限值边界仍失败：19 项失败全部是 `ids=OK / probs=FAIL / 输入不变=True`，
> 首错 `got=0x75000000 want=0x00000001`，即 `2^-149` 被写成 `2^107`。
> 按本轮约定「若有限值边界仍失败，保存结果停止」，**判 `reject`**：不保留 C2 作为可交付候选，
> 不实施公共接入，不再增加候选。

---

## 1. 起点与范围

| 项 | 值 |
| --- | --- |
| 基线提交 | `117c0534320c8501e9b099447453d8e059204320` |
| C1 提交（保留） | `12e1599634bc7552f5a82be3cc3e77e1c5ceded1`（297 行，`13cc1c797c3b…`） |
| 工作树 | `FG-vllm-cand-r5`，分支 `cand/iluvatar-fp64-pack-logprobs`，HEAD **仍是 12e1599** |
| C2 形态 | 工作树内**未提交改动**（`git status` 1 行：`M …/_iluvatar/private_kernels.py`），406 行，`561f89f30e51c699…` |
| 改动范围 | 只有 `src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py` 一个文件 |

C2 之所以不提交：本轮要求「保留 C1 提交及其原始失败记录」。把 C2 留在工作树里，
`12e1599` 这个提交对象与 round 23 的失败记录都不会被覆盖；两份 diff 分别按
「相对 C1（`git diff HEAD`）」与「相对基线（`git diff 117c053`）」取，见 §4。

本轮明确不做的三件事，逐条核对：

| 约定 | 执行 |
| --- | --- |
| 不另开「硬件还是编译器」的设备归责实验 | 未做。归因只用 CPU 复现（`hypo_cpu.py`），不新增设备探针 |
| 不实施公共接入 | 未做。只提交草案（`…-r24-public-hook-proposal.md`），`git status` 只有那 1 行 |
| 不上传 GitHub | 未做。无 push、无 PR、无远端交互 |
| 不覆盖旧日志 | 未做。round 23 的 `artifacts/` 原样保留；本轮日志另存 `round24/` |

---

## 2. 离线工作（全部在源码树外）

### 2.1 归档材料复核：两类问题分开记录

round 23 留下的裸 kernel、日志、IR 与设备二进制按「问题归属」拆成两张表，**不合并成一句「后端对 f64 有问题」**：

| 编号 | 现象 | 触发条件 | 归属 | 本轮是否依赖 |
| --- | --- | --- | --- | --- |
| D1 | `llvm.bi.load.kop.v1f64` 在合法 FP64 地址上返回 `0` | 任何 typed f64 读取 | 指令/库层 | C2 **绕开**（载荷按 int64 读） |
| D2 | `fptrunc double -> float` 对 `exp==0x7FF` 与带符号零错误：`-0→-2.0`、`+inf→1.0`、`-inf→-1.0`、`NaN→1.5` | 四行裸 kernel 即可复现，与 mask/where 无关 | 指令/库层 | C2 **绕开**（特殊值走整数域） |
| D3 | 有限值窄化的边界行为异常（次正规 / 下溢区） | 只有真机数据，本轮才有 CPU 模型 | **未定级**（见 §6） | C2 **未绕开**（按用户指令沿用现有转换） |

D3 在 round 23 只表现为「specials 用例失败」，没有分开记录；本轮把它单独列出来，
并给出一个可复现的 CPU 模型（§6）。

### 2.2 C2 相对 C1 的三处语义修订

| # | C1 的做法 | C2 的做法 | 为什么 |
| --- | --- | --- | --- |
| 1 | 适配器靠**固定位置**（第 6 个）认 FP64 载荷 | 从 `fp64.arg_names` 里 `names.index("src_logprobs_ptr")` 取真实下标；位置参数与关键字参数两种调用形态都支持；同名同时出现在位置与关键字 → `TypeError`；**别处**还有 f64 张量 → `ValueError`；找不到或载荷不是 f64 → `None`（委托） | 「按位置」在签名变化时会静默错位；「按名字」不会 |
| 2 | `FP64_CONFIG = {"BLOCK_ROWS": 1, "WARPS": 4, …}` **硬覆盖**，并且**绕过 tuner** 直接走 `jit_function` | 删除 `FP64_CONFIG`，删除绕过；`__getitem__` 的 FP64 分支原样转发 `self.fp64[grid](*args, **kwargs)` | 覆盖配置等于替调用方决策；绕过 tuner 等于丢调优契约 |
| 3 | 只有「int64 位型读入 → bitcast → `.to(float32)`」一条路 | **先按 i64 位型分类**：`exp==0x7FF & mant==0` → `±Inf`；`exp==0x7FF & mant!=0` → `NaN`；`exp==0 & mant==0` → `±0`；这三类直接在整数域拼 f32 位型；其余有限值仍沿用原转换 | 特殊值本来就不该经过那条已证明有错的转换链 |

保留下来的 C1 行为（用户要求「保留调优候选、调用方显式配置、非 FP64 委托」）：

* 调优配置、key、`prune_configs_by`、`warmup/rep`、`use_cuda_graph` 与公共 kernel **同一份**（`runtime.get_tuned_config("pack_logprobs")` + `_prune_request_tiles` 原样副本）；
* 调用方显式传 `BLOCK_ROWS / WARPS / num_warps / num_stages` 时原样透传，不被改写；
* 载荷不是 f64 → `return self.default[grid](*args, **kwargs)`，一个字节都不碰。

### 2.3 实现层面的三处修正（都是踩过的坑）

1. **`_request_tile` 必须原样复制，不能内联 `tl.arange`。** 公共 `batch_shard.py` 的两个分支都通过
   `_request_tile(BLOCK_ROWS, BLOCK_SIZE, WARPS, USE_LAYOUT)` 取 `rows/cols`，`USE_LAYOUT` 为真时
   会套 `tle.gpu.set_layout`。这是公共契约的一部分（Iluvatar 上 `_HAS_LAYOUT=False`，恒走裸
   `tl.arange` 分支，但代码路径必须同形，否则一旦 `_HAS_LAYOUT` 变化就会分叉）。C2 把
   `_HAS_LAYOUT`、`_request_tile`、`_prune_request_tiles` 三件按基线逐字复制。
2. **不要把位型常量做成 `tl.constexpr`。** `NEG_INF_F32_BITS = tl.constexpr(-8388608)` 有两处隐患：
   jit 函数体读模块级全局量受限；`tl.where(cond, tl.constexpr(int), x)` 可能把分支推导成 int64，
   后面 `to(tl.float32, bitcast=True)` 会因元素宽度不匹配编译失败。改为 kernel 内
   `tl.zeros_like(bits32) - 8388608`，`sign_bit` 用 `sign32 << 31` 而不是乘 `-2**31`。
3. **`_narrow_f64_bits` 全程钉在 int32。** `raw >> 63` 得到的 int64 显式 `.to(tl.int32)`；
   掩码列（`src_mask=False`，此时 `raw==0`）最后统一 `tl.where(src_mask, bits32, 0xFF800000)`，
   与公共实现的 `other=float("-inf")` 对齐。

### 2.4 CPU 独立参考：两条互不依赖的路径 + pinned 断言

`round24/cpu_ref_f64_to_f32.py`（14,481 B，`902e9d37…`）给出**三条**结果，其中前两条是参考：

| 路径 | 实现 | 角色 |
| --- | --- | --- |
| `struct_narrow` | CPython `struct.pack('<f', x)`，C 库 RNE，溢出抛 `OverflowError` | 独立参考 A |
| `exact_narrow` | `fractions.Fraction` 精确有理数 + 手写 `_round_half_even` | 独立参考 B |
| `kernel_model` | C2 整数域规则的 Python 忠实复刻 | **被测对象，不是参考** |

覆盖 **59 个样本 / 12 类**：`exact_f32=8、inexact=9、tie=4、tie_lo=4、tie_hi=4、
overflow=6、boundary=5、underflow=6、zero=2、inf=2、nan=6、f64_subnormal=3`，
加 **10 条 pinned 断言**（`-0→0x80000000`、`+inf→0x7F800000`、`-inf→0xFF800000`、
`ovf_thr→inf`、`2^-150→0`、`2^-151→0`、`2^-149→0x00000001`、`2^-126→0x00800000`、
`f32 max 之上第一次溢出→inf`、padding 列 `0xFF800000`）。

结果：**PASS —— 双参考一致，C2 的整数域分类与期望位型吻合。**

一处必须写明的不一致：`struct` 会**保留 NaN payload**（如 `0x7FFFFFFF`），而
`exact`/`kernel` 统一给 `0x7FC00000`。故 NaN 只比较「是不是 NaN + 符号是否一致」——
这与仓库既有 `equal_nan=True` 契约一致，不额外要求 payload。

另加 **A5：`torch` CPU 收窄 ≡ 双参考**（60 个临界位型全一致），用这条给后面的
向量化参考 `narrow_vec` 背书——大形状（512×4×1025，2.1M 元素）不可能逐元素跑 Fraction。

### 2.5 strided 造数修正与它的自证

造数改成三段：**CPU 整数位型 → 设备 int64 存储 → 目标布局 + 等宽 FP64 视图**。
`make_f64_payload(bits2d, strided)` 返回 `(f64_view, proof, want_flat)`，`proof` 记录
`storage_equal`（按 int64 回读整块存储）与 `view_equal`（按布局回读）两项。

设备实测：

```
[FAIL] strided/f64 / 造数自证          storage=True  view=False  elem=8
[FAIL] strided/f64/ragged/br2 / 造数自证  storage=True  view=False  elem=8
[FAIL] benchmark/f64/strided 造数自证   proof 不成立
```

即：**int64 存储拷贝是对的，`as_strided` 视图的回读不对。** 这必须定性——是脚本错还是设备行为。
用 `hypo_cpu.py`（纯 CPU，`rows, cols, roww, off = 4, 6, 9, 3`）复现同一段逻辑：

```
f64 shape=(4, 6) stride=(9, 1) off=3 elem=8
back.shape=(4, 6) want.shape=(4, 6) equal=True
按 want_flat 顺序逐元素核对: True
直接按存储下标核对: True
```

**CPU 上 `equal=True`，两个反证也成立** ⇒ 造数逻辑本身没有缺陷，设备侧 `view=False`
是设备 `as_strided/contiguous/view(dtype)` 的行为问题，**不属于候选责任，但 strided 覆盖因此不成立**
（按本轮标准「strided 覆盖成立才能保留 C2」，这一条独立于有限值也足以否掉 C2）。

---

## 3. 现场预检

| 项 | 实测值 |
| --- | --- |
| SSH | 复用 round 23 成功的完整参数（端口 <BASTION_PORT>、`<SSH_KEY>`、`<SSH_LOGIN>` 用户名、`<BASTION_HOST>`），不使用 `~/.ssh/config` 里那个错误租户的别名 |
| 宿主 | `biv150-host-a`；宿主 shell **没有** `ixsmi`（只在带设备映射的容器里可用），故卡占用一律在容器内看 |
| 镜像 | `<INTERNAL_REGISTRY>/flagos-runtime/flagos-runtime-iluvatar-corex4.4.0:2.1.2`，`Image=sha256:eef087a8beae5154096175eaf65c8fc8fee33b8d30ace659af6e0f5831538e55` |
| 容器 | `r24_c2`（按 4.4.0 自建），`Privileged=false`，`Devices=/dev/iluvatar6->/dev/iluvatar6 /dev/itrctl->/dev/itrctl`，`ILUVATAR_VISIBLE_DEVICES=0`、`CUDA_VISIBLE_DEVICES=0`，`<DATA>:/work` |
| 卡 | 容器内 `ixsmi -L` 只有 1 张：`GPU 0: Iluvatar BI-V150 OAM (UUID: <GPU_UUID_PREFIX>-…)` = **物理卡 6**（UUID 按公开材料规则不记录） |
| 代码 | `HEAD=12e1599634bc7552f5a82be3cc3e77e1c5ceded1`，分支 `cand/iluvatar-fp64-pack-logprobs`，`git status` 1 行（C2） |
| 测试工具 | 容器内恢复 `pytest 9.2.0`（`iniconfig 2.3.1 / pluggy 1.7.0 / pygments 2.21.0`），与 round 18 留存证据一致；**未使用占位模块** |
| 未更换 | torch 2.7.1 / triton 3.6.0（FlagTree 0.6.1+iluvatar3.6）/ FlagGems 5.3.5 / 驱动 4.4.0 全部未动；未安装 vLLM |

一处必须记下的现场变化：现成容器 `<DRIFTED_CONTAINER>` 已经漂移成
`corex4.5.0:2.3.0`，与本任务钦定的 4.4.0 不符，**未使用**，改为按 4.4.0 自建 `r24_c2`。
另一处：`pip install pytest` 首次「`exit=0` 但没装上」，原因是 `pip` 不在 PATH；
改用绝对路径 `/flagos/bin/pip`（26.2.1）并先探网络（`pypi=200`）才成功。

---

## 4. C2 的两份 diff

| 文件 | 内容 | 行数 | sha256 |
| --- | --- | --- | --- |
| `round24/c2_vs_c1.diff` | `git diff HEAD`（C2 相对 C1 `12e1599`） | 708 | `d879db0aedc2b102…` |
| `round24/c2_vs_base.diff` | `git diff 117c053`（C2 相对基线） | 412 | `5b7f67d34e609784…` |

相对基线的净效果：**新增 1 文件 / 406 行 / 无删除**（`406 0 src/…/private_kernels.py`）。
相对 C1：`406 insertions, 297 deletions`——因为 C1 的 297 行基本被重写，不是增量补丁。

C2 的语义清单（与 §2.2/§2.3 一一对应）：

1. `_HAS_LAYOUT` / `_request_tile` / `_prune_request_tiles` 三件按基线逐字复制；
2. `@libentry` + `@libtuner(configs=runtime.get_tuned_config("pack_logprobs"), prune_configs_by={"early_config_prune": _prune_request_tiles}, key=["NUM_REQS","max_num_logits_per_req","num_logprob_cols"], warmup=5, rep=30, use_cuda_graph=runtime.device.name=="cuda")`，与公共同形；
3. `_pack_logprobs_kernel` 19 参数签名逐个对齐（含 `PACK_RANK: tl.constexpr = False`）；
4. `BLOCK_ROWS == 1` 与多行两个分支都走 `_request_tile` + `_narrow_f64_bits`；
5. `_PackLogprobsFp64Dispatch`：`__slots__ = ("default","fp64","fp64_jit","_names","_index")`，`_locate` 按名定位、`rewrite` 换等宽 int64 视图、`__getitem__` 原样转发、`jit_function` 返回 `_JitDispatch`、其余属性 `__getattr__` 落到 `default`；
6. 导出表只有一条：`PRIVATE_KERNELS = {("flaggems_vllm.ops.batch_shard", "_pack_logprobs_kernel"): pack_logprobs_kernel_override}`。

---

## 5. 唯一一次有界回归

执行形式与用户给定的完全一致（`run.sh` 包一层，470 B，`2c1004cd…`）：

```
timeout --kill-after=5s 600s \
  env PYTHONPATH="/opt/flagtree:$FG_REPO/src:$FG_REPO" \
  /flagos/bin/python3 -u "$RUN_DIR/regress_c2.py"
```

| 项 | 值 |
| --- | --- |
| 进程数 | **1**（脚本开头自报 `进程号 = 341（本脚本全程只此一个 python 进程）`） |
| 设备脚本耗时 | **15.5 s** |
| 外层 wall | `[EXIT] rc=1 wall=18s` |
| 结果 | `OK=32 FAIL=19 SKIP=0 WARN=0 总=51`，最后 `rc=1` |
| 预算 | 600 s 上限，实际用掉 2.6 %；总预算 30 分钟未超 |
| 重跑 | **无**。这是本轮唯一一次设备执行；脚本缺陷一律在 CPU 侧用 `hypo_cpu.py` 归因，没有「改脚本再重启设备」 |

### 5.1 通过的 32 项（关键项）

| 组 | 项 | 证据 |
| --- | --- | --- |
| A1 | 候选文件语法 | `sha256=561f89f30e51c699 bytes=16316 defs=7` |
| A2 | 双参考 59 样本 / 12 类 + 10 条 pinned | `PASS` |
| A3/A5 | 布局语义、`torch`-CPU 收窄 ≡ 双参考 | `60 个临界位型全部一致` |
| A4a–A4g | 适配器定位：位置命中 `where=6`、关键字命中 `where='src_logprobs_ptr'`、非 f64 委托 `hit=None`、位置+关键字冲突→`TypeError`、别处有 f64→`ValueError`、rewrite→`dtype=torch.int64 stride=(7,1) off=3`、委托路径不改参数 | 7/7 |
| B1 | 命中证据（绑定级，**诊断性**） | 链 A `_gather_logprobs_tensors.__globals__` → 适配器 `True`；链 B `getattr(impl,'_pack_logprobs_kernel')` → 适配器 `True`；`adapter: arg_names 含 src_logprobs_ptr=True index=6`；`fp64_jit = JITFunction(…_iluvatar.private_kernels:_pack_logprobs_kernel)` |
| 调优契约 | 公共实现 f32 正常入口可用 `best=BLOCK_ROWS:1, WARPS:1, num_stages:1`；C2 委托 f32 同款 `best` | 两条都 OK ⇒ C2 没有破坏 tuner |
| 原始失败形状 | `n1k1c1` 的 `0xBFE5DCF6E0000000` / `-0` / `+Inf` / `-Inf` / `NaN` 全部 `probs=OK`，外加 `n1k1c1` 调优入口 `best=BLOCK_ROWS:4, WARPS:1` 也 OK | **round 23 的失败形状与特殊值都翻了** |
| 其它 | `specials/src_short(c8,w0)`、`packrank/c1`、`empty/n0`、`empty/total0`、`dtype/f32|f16|bf16 委托逐位一致`（`ids=True probs=True`）、`benchmark/f32/min`、`临界位型覆盖 60/60` | |

### 5.2 失败的 19 项

全部满足同一个指纹：**`ids=OK / probs=FAIL / 输入不变=True`**——只错窄化数值，不错索引、不错布局、
不改输入。唯一的例外是 3 项 strided「造数自证」（§2.5）与 4 项 benchmark（同源于窄化）。

| 组 | 项 | 备注 |
| --- | --- | --- |
| specials | `n4k3c8/ragged`（br=1、br=2）、`全临界位型`（br=1、br=2、br=4）、`src_short(c8,w3)`、`调优入口`（`best=BLOCK_ROWS:32, WARPS:4`） | `调优入口` 的 `best` 是 tuner 自己选的，说明调优链路通，失败只在数值 |
| packrank | `c6(true)`、`c6/ragged/br2`、`c8(false)`、`c21(true)`、`c64(false)/br4` | `c1` 通过（只有 1 列，无窄化空间外的情况） |
| strided | `strided/f64`、`strided/f64/ragged/br2`、`benchmark/f64/strided` | 造数自证 `storage=True view=False` |
| 大形状 | `ext/512x4x1025` | 同源 |
| benchmark | `f64/min`、`f64/pad`、`f64/truncate` | 走真实 `make_case/run_candidate/check_case` |

---

## 6. 首错与归因

### 6.1 首错 traceback（原文）

```
===== 首错 traceback =====
benchmark/f64/min
Traceback (most recent call last):
  File "<RUN_DIR_R24>/regress_c2.py", line 625, in one
    B.check_case(case)
  File "<REPOS_ROOT>/FG-vllm-cand-r5/benchmark/test_batch_shard.py", line 345, in check_case
    torch.testing.assert_close(output.cpu(), ref, rtol=0, atol=0, equal_nan=True)
  File "/flagos/lib/python3.12/site-packages/torch/testing/_comparison.py", line 1526, in assert_close
    raise error_metas[0].to_error(msg)
AssertionError: Tensor-likes are not equal!

Mismatched elements: 1 / 29 (3.4%)
Greatest absolute difference: 1.6225927682921336e+32 at index (7,)
Greatest relative difference: inf at index (7,)


===== 首处位型不一致 =====
specials/n4k3c8/ragged [jit] br=1 ids=True probs=False inv=True idx=7 got=0x75000000 want=0x00000001 不一致 17 处
```

### 6.2 两条线索指向同一个数

* `want=0x00000001` 就是 `2^-149`（f32 最小次正规）。
* `got=0x75000000` 的指数域是 `0xEA = 234`；`2^-149` 的偏置指数是 `-149 + 127 = -22`，
  按 **8 位截断**正好回绕成 `234`。换句话说：设备把极小值按「正规化形式 + 指数域回绕」写出，
  而不是 RNE 到次正规。
* `benchmark/f64/min` 的 `Greatest absolute difference: 1.6225927682921336e+32` 正好是
  `2^107`，而 `0x75000000` 作为 float32 就是 `2^(234-127) = 2^107`。**幅度、下标、处数三项对上。**

`2^-149` 的位型在临界集里是 `crit[7]`（`exact_f32` 的第 8 个样本），而用例
`specials/n4k3c8/ragged` 的 `bits2d[r][c] = crit[(r*8+c) % 60]`，所以
`idx = 0*8+7 = 7` — 与首错下标完全一致。

### 6.3 CPU 模型：`wrap_model`

把「C2 语义 + 有限值落在 f32 次正规/下溢区时指数按 8 位回绕」写成一个纯 Python 模型
（`hypo_cpu.py`，6,440 B，`af5b7248…`；结果 `hypo_cpu.log`，1,907 B，`dd220d0e…`）：

| 用例 | 模型预测 | 设备实测 | 判读 |
| --- | --- | --- | --- |
| `benchmark/f64/min` | 1 处，`idx=7`，`pred=0x75000000 ref=0x00000001` | **1/29，`index (7,)`，幅度 `2^107`** | **处数 + 下标 + 幅度三项全中** |
| `specials/n4k3c8/ragged` | 10 处，首处 `idx=7` `0x75000000 vs 0x00000001` | **17 处，首处 `idx=7` 同一位型** | **首错完全命中，总数只解释 10/17** |
| `benchmark/f64/pad` | 1 处，`idx=13` | `nan at index (12,)` | 未命中 |
| `benchmark/f64/truncate` | 3 处（`idx=9,10,21`） | `nan at index (33,)` | 未命中 |

结论要写得比「假设成立」更窄：

* **`benchmark/f64/min` 已被完全解释**：一个 `2^-149` 被写成 `2^107`，处数/下标/幅度三项吻合，
  这条是硬证据；
* `specials/n4k3c8/ragged` 的**首错**同源，但 17 处里只有 10 处能被这个模型覆盖，
  剩下 7 处**未逐一定性**（不能在不能重跑设备的前提下硬编故事）；
* `pad` / `truncate` 两项的实测首错位置与模型不同（`(12,)` / `(33,)` 且报 `nan`），
  说明有限值路径上**还有别的分支**（可能涉及溢出区与 padding 列的交界），本轮不做进一步归因。

### 6.4 这不是 C2 引入的

* 三项 strided 造数自证里 `ids` 全对、`输入不变=True`；`dtype/f32|f16|bf16` 委托与公共实现逐位相同
  ⇒ C2 的整数域分类、布局、索引、掩码、padding 都没有引入偏差。
* 特殊值（±0/±Inf/NaN）在 `n1k1c1` 上全部翻正，而 round 23 里它们是 `-2.0/1.0/-1.0/1.5` ⇒
  C2 想修的那一半确实修好了。
* 剩下的失败全部落在「有限值 → `.to(tl.float32)`」这一条**用户明确允许沿用**的路径上。

---

## 7. 覆盖不足项（必须逐条列出，不能用「19 项失败但不扩大」替代）

1. **strided 未覆盖成立。** CPU 复现证明造数逻辑正确，设备侧 `view=False` 是设备行为；
   但按标准「strided 覆盖成立才保留 C2」，它没有成立。这一项**与候选对错无关**，但堵住了「保留」。
2. **60 个临界位型只做到「被覆盖」，没做到「逐位型隔离」。** `临界位型覆盖 60/60` 是**覆盖度**，
   不是**通过度**：承载它们的 `specials/全临界位型/br1|br2|br4` 三个用例整体 FAIL。
   由于不允许重跑设备，无法给出「哪几个位型单独通过」的清单。
3. **`n1k1c1/全临界位型` 这个名字有水分**：`n=k=c=1` 只有 1 个元素，该用例实际只覆盖 `crit[0]=1.0`。
   真正的全临界覆盖在上一条；转录里保留原名但不据此宣称覆盖。
4. **`pad` / `truncate` 的失败未定性**（§6.3）。
5. **公共接入未做**，所以 `gather_sampler_output` 端到端仍未跑通；命中证据只到**绑定级**
   （链 A/链 B 在本进程内临时绑定为 True），**不构成官方验收**。
6. **官方 `/flagos/bin/flagos-optest` 两阶段未运行**：公共接入未获授权，按约定不实施。
7. **其他后端未实测**：本轮只有 Iluvatar 一张卡。
8. **候选延迟未测**：`profile 0`，`baseline/speedup` 继续为 `null`，不作性能验收。

---

## 8. 判读

**`outcome = reject`。**

理由链，按用户给定的正确性标准逐条对：

| 标准 | 结论 |
| --- | --- |
| 有限值与独立 CPU 参考按既有契约比较 | **不通过**（`benchmark/f64/min` 1/29、`pad`/`truncate` 失败） |
| ±0 查符号位、Inf 查符号 | **通过**（`n1k1c1` 四个位型 OK） |
| NaN 按原 `equal_nan` 契约 | **通过**（不追加 payload 要求） |
| IDs / rank / 应写位置 / 未写位置 / 尾部哨兵 / 输入不变性分别检查 | **通过**（`ids=OK`、`输入不变=True` 贯穿 19 项失败用例） |
| 所有有效检查通过且 strided 覆盖成立 | **未满足**（有限值 + strided 两条都缺） |
| 非加宽比例不能替代舍入边界覆盖 | 本文不使用任何加宽比例作为接受依据 |

所以不是 `keep`。也不是 `blocked`：round 23 判 `blocked` 是因为当时缺陷**未定级**；
现在 C2 已经按「特殊值走整数域」把可绕的部分绕掉了，剩下的失败**明确落在用户本轮明令
不得顺手升级的那条路**（完整整数域转换）。继续等不等于有进展，故不选 `blocked`。

按用户第七条，**不修 C2、不加候选、不重跑设备**：C2 保持 `561f89f3…` 原样归档，
本轮到此停止。

## 9. 下一步（下一轮，需要新授权）

要让有限值也成立，唯一没试过的路是在 kernel 内做**完整整数域 f64→f32 转换**：
自己实现 RNE、次正规、溢出到 Inf、下溢到 0/最小次正规，完全不经 `.to(tl.float32)`。
这与用户本轮「不在本轮顺手升级成完整整数域转换」直接冲突，故**没有做**，只作为下一轮的提案：

* 参考已就绪：`cpu_ref_f64_to_f32.py` 的双参考 + 10 条 pinned 断言可以直接当验收金标准；
* 风险已知：`2^-150` 的中点、`f32 max` 之上的溢出阈值、f64 次正规（`5e-324`）这三处最容易写错；
* 规模未知：`_narrow_f64_bits` 会从 33 行涨到 100 行上下，且 `specials/全临界位型` 必须逐位型隔离出报告；
* 前置条件：公共接入需先获授权（否则仍只能做树外诊断），且 strided 造数需要另一条不依赖
  设备 `as_strided` 的路径（例如 CPU 造好后 `copy_` 进目标布局的 dense 缓冲，再用 stride 视图读）。

## 10. 保留与清理

保留：

* C1 提交 `12e1599634bc7552f5a82be3cc3e77e1c5ceded1` 原样在分支上，C2 是它之上的**未提交改动**；
* C1 源文件与 round 23 全部 `artifacts/`（含失败的 `regress.log`）未动；
* 本轮全部脚本（含作废的 `smoke_import.py` / `smoke_adapter.py` 两次冒烟）与两份日志；
* C2 的两份 diff。

未做：无 push、无 PR、无公共文件改动、无 CI/依赖/驱动/编译器改动、未覆盖任何旧日志。

清理：容器 `r24_c2` 删除（见 §11 末尾），删除后核对 `/dev/iluvatar6` 无残留进程。

## 11. 产物哈希

| 文件 | 字节 | sha256 |
| --- | --- | --- |
| `_iluvatar/private_kernels.py`（C2） | 16,316 | `561f89f30e51c699a160b148b64555b4f987b76a91cf2d889e45510b6fa72749` |
| `_iluvatar/private_kernels.py`（C1，round 23） | — | `13cc1c797c3b38b4adc1f3bbe3c3bda8148bc6f944b089648cefc4899ac297e9` |
| `round24/c2_vs_c1.diff` | 29,170 | `d879db0aedc2b10265233c86efacff68914ef78bf8c562f996d26438f2f63e21` |
| `round24/c2_vs_base.diff` | 17,008 | `5b7f67d34e609784e11582c440109c5b7d544714758efd1e5f9764d154d6a78a` |
| `round24/cpu_ref_f64_to_f32.py` | 14,481 | `902e9d371524e2f3c7e93daac09ceb9c2491f063a7d14dd04746dd967f5e4679` |
| `round24/regress_c2.py` | 37,320 | `a635b3ff788aea7fb38c4a9e8c42e05ddf977fa9d059fa987c94d905dfb08990` |
| `round24/regress_c2.log` | 20,119 | `de44c94b25b87947b5f179af3d27e3eb21d560ae6978f8a1bb0c0c3885a62a9b` |
| `round24/hypo_cpu.py` | 6,440 | `af5b724891759987c9e6012ca0864b52b1b37a6a58ab87005404ca29e3eef1dc` |
| `round24/hypo_cpu.log` | 1,907 | `dd220d0e93f8075f6f3956d66f78cf50742047e2da7555656e8f0bbe2ed3266a` |
| `round24/run.sh` | 470 | `2c1004cd177cdc2ac659bc2c468f31bf513126c27ec328976a1f58e14513ab3e` |
| `round24/smoke_import.py`（作废，仅留档） | 960 | `44166e0f9f92da0eb91c5058a3cbe100e0366f2b4ce50e310a3389f57bc76e79` |
| `round24/smoke_adapter.py`（作废，仅留档） | 1,481 | `71b1c3eacce1daed0942f5ec1b61e90d9a6de0410e3b53a179b7d71116217509` |

运行时事实：设备进程 **1** 个（pid 341），设备脚本 **15.5 s**，外层 wall **18 s**，
容器 `r24_c2` 已在收尾时删除，`/dev/iluvatar6` 无残留。

---

## 附录 B：round 25 追加更正（2026-11-30）

**性质**：本附录是 round 25 读实际文件（`regress_c2.py`、`benchmark/test_batch_shard.py`、
C2 源码）后对 round 24 报告两处表述的更正。**§1–§11 的原始日志、原始数据、原始哈希
一概不变**；round 24 的总判定（C2 = reject）不受影响。更正依据与逐项证据见
`evidence_2026-11-27/round25/RESULT_c3_offline.md`。

### B.1 `regress_c2.py:608` 用源 stride 重建输出期望 ⇒ pad/truncate 两项 FAIL 撤回归因

* **错误**：树外脚本重建输出期望时，把**源** stride（`case.args[7]`）当成了输出视图的
  stride。实际上 benchmark 的输出视图 `src_width != c`（pad = `c-3`、truncate = `c+5`）
  时，输出块自己的 stride 是 `c+3`（strided）或 `c`（dense），与源 stride 不同。
* **后果**：`benchmark/f64/pad`、`benchmark/f64/truncate` 两项的「期望」本身就是错布局，
  这两项 FAIL **不能归因给后端**——比较的是候选输出与一个布局错误的期望。
* **维持不变**：`benchmark/f64/min` 的 `1/29`（idx 7，`2^107`，绝对差
  `1.6225927682921336e+32`）**仍是真实窄化失败**——dense 场景下源 stride 与输出
  stride 恰好相等（都是 `c`），该项期望布局是对的；且该首错已被 CPU 模型
  （次正规区指数 8 位回绕）三重命中（处数/下标/幅度）。
* **因此 round 24 报告中所有「19 项 probs=FAIL」的表述应读作**：其中至少
  `pad`、`truncate` 两项的失败是脚本期望错布局所致（撤回归因），其余 17 项
  （含 `specials` 10 项与 `min`）归因维持。
* **未定项**：`pad` 的 `nan at (12,)`（行 2 列 0，写入区）与 `truncate` 的
  `(33,)`（行 5 列 3，**尾部哨兵区 24..40**）两个首错位置在错布局期望下无法解读
  ——`(33,)` 若设备真写了哨兵区属于越界写，但该结论只有在修正期望后重测才能成立。
  本轮对其不做任何归因。
* **修正验证**：round 25 用 `expected_block_r25.py` 的 `rebuild_blocks()`（只用
  out_view 自己的 shape/stride/storage_offset，并核对实参 stride）重建整块期望，
  5 个用例（pad/truncate/dense × dense/strided）与 `ideal_blocks()` 按 make_case
  原样语义构造的期望逐位一致；对每个用例故意扰动一个输出元素 + 一个尾部哨兵，
  10/10 全部被比较器发现（比较器灵敏度已证）。

### B.2 strided 归因措辞修正：一步穿过三件事，不能断言是 as_strided

* **错误**：round 24 报告把 strided 自证失败（`same_view=False`）写成
  「设备 `as_strided` 行为」。
* **实际步骤**（`regress_c2.py:148-183` 第 6 步）：
  `f64.contiguous().view(torch.int64).cpu()` 一步同时穿过**三件事**：
  ① FP64 strided 张量的 `contiguous()` 复制；② dtype 重解释；③ typed D2H 回读。
  现有证据**无法区分是哪一件**导致 `view=False`。
* **更正后表述**：「strided 造数的设备侧自证失败，发生在 `contiguous() + view(int64)
  + cpu()` 的组合路径上，三件事中的哪一件未定性」。
* **维持不变**：CPU 复现造数逻辑 `equal=True`（含两条反证）——脚本造数逻辑本身
  无缺陷；`storage=True / view=False` 的原始记录不变。
* **修正方向**：round 25 的 `strided_plan_r25.py` v2 方案让验证路径不再经过这三件事
  ——int64 gather 按独立计算的元素地址 `addr(r,c)=off+r*roww+c` 回读 +
  布局元数据只查指针算术（`data_ptr` 差值、`stride==(roww,1)`、`storage_offset==off`），
  设备侧函数已备好，待下一轮执行。

### B.3 对 round 24 结论的净影响

| 项 | round 24 原判 | 更正后 |
| --- | --- | --- |
| C2 总判定 | reject | **reject（不变）**——有限值链仍是 `fptrunc`，19 项中 17 项归因维持 |
| `benchmark/f64/pad` | FAIL（归因候选） | FAIL 撤回归因（期望错布局），待修正脚本重测 |
| `benchmark/f64/truncate` | FAIL（归因候选） | FAIL 撤回归因（期望错布局），待修正脚本重测 |
| `benchmark/f64/min` | FAIL 1/29（归因候选） | **维持**（dense 下源/输出 stride 巧合相等，期望正确） |
| strided 自证 | 「设备 as_strided 行为」 | 「contiguous+view+cpu 组合路径，三件事未定性」 |
| 原始日志 | — | **不变**（`regress_c2.log` 哈希 `de44c94b…` 仍有效） |
