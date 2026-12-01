# round 4：同一 FP64 输入改走原始 i64 位型读取 + 位重解释 + FP32 转换，是否精确正确

- 任务：`iluvatar-gso-corex440`（actual / adaptation）
- 起点：FlagGems-vllm `117c0534320c8501e9b099447453d8e059204320`，未改任何生产文件
- 环境：Iluvatar BI-V150 OAM / COREX 4.4.0（runtime 4.4.0、driver 4.4.0、内核模块 4.4.0）
  / python 3.12.13 / torch 2.7.1 / triton 3.6.0（FlagTree）/ flag_gems 5.3.5
- 判据：f64 `0xbfe5dcf6e0000000`、f32 `0xbf2ee7b7`、尾部保持原哨兵；且实际编译产物里**读取类型未被替换**
- 预算：1 个设备进程、≤2 次诊断 kernel、profile 0、探针 180 s、总窗口 15 min

---

## 1. 静态核对（先做，不动设备）

从受控归档读回 round 3 的 `probe_r21.py`、`probe.log` 与全部编译产物，结论三项：

| 核对项 | 结果 |
| --- | --- |
| `dump()` 调用位置 | 只在第 197–200 行、即三条 `launch()` **之后** ⇒ **V2 成立**：`out_a_f64` 没有 launch 前基线 |
| `tail_ok` 的比较对象 | 用的是 `bits64(SENTINEL)`，不是 `bits64(0.0)`（写作过程中已改，归档版正确） |
| ttir → llir 数据流 | `tt.load %v_2, %m_0 : tensor<4x!tt.ptr<f64>>` → `arith.truncf tensor<4xf64> to tensor<4xf32>` → `tt.store %1, %2, %m_0`，与 llir 的 `bi.load.kop.v1f64` → `fptrunc` → `stp.vs.pred.i32` **一一对应**，中间没有第三种读取 |

据此按用户要求做了两处**文字**修正（原始实验结果与原始判读一律保留）：

1. `tasks/iluvatar-gso-corex440/task.json` 的 `next_step`：原来把位型分支写反（「读出 `0xbfe5dcf6e0…` ⇒ load 本身错」），
   已改为「读出正确位型 ⇒ load 正确、round 3 判读被推翻；读出全 0 ⇒ load 本身错」。
2. round 3 的确定性归因改为「首要嫌疑、待确认」：B 路径只能证明零值出现在 `fptrunc` 的**输出**，
   不能把责任单方面判给读取侧；且其主力证据 `out_a_f64` 按 V2 缺 launch 前基线。
   补记写进 `plan-r4.md`、`R-…-003.json` 的 `provenance.notes` 与本文件第 3 节的上一版。

## 2. 设备前置

| 项 | 实测 |
| --- | --- |
| 物理卡 6 | 68 MiB / 32768 MiB，0 %，无占用进程 |
| 物理卡 7 | 68 MiB / 32768 MiB，0 %（未使用） |
| 容器 | `r22_probe`，`priv=false`，`devs=[/dev/iluvatar6, /dev/itrctl]`，`binds=[<DATA>:/work]`，`--network host`，shm 8g |
| 镜像 | `sha256:eef087a8beae5154096175eaf65c8fc8fee33b8d30ace659af6e0f5831538e55`（与 round 1–3 同一镜像） |
| 容器内枚举 | `device_count=1`，逻辑 0，回读 UUID 与物理卡 6 一致（UUID 及其前缀按公开材料规则不记录）；卡 7 不可见 |

## 3. 探针设计

两条 kernel，各 launch 一次，**读同一个源槽**（`src_i64 = src_f64.view(torch.int64)`，`data_ptr` 相同，设备侧视图不拷贝）。

```python
@triton.jit
def k1_native_f64_load_then_bitcast(src_f64_ptr, out_i64_ptr, BLOCK: tl.constexpr):
    offs = tl.arange(0, BLOCK); m = offs < 1
    v = tl.load(src_f64_ptr + offs, mask=m, other=float("-inf"))
    bits = v.to(tl.int64, bitcast=True)
    tl.store(out_i64_ptr + offs, bits, mask=m)

@triton.jit
def k2_raw_i64_load_then_bitcast(src_i64_ptr, out_f32_ptr, out_bits_ptr, BLOCK: tl.constexpr):
    offs = tl.arange(0, BLOCK); m = offs < 1
    raw = tl.load(src_i64_ptr + offs, mask=m, other=0)
    v = raw.to(tl.float64, bitcast=True)
    f = v.to(tl.float32)
    tl.store(out_f32_ptr + offs, f, mask=m)
    tl.store(out_bits_ptr + offs, f.to(tl.int32, bitcast=True), mask=m)
```

设计要点：

- k1 把 load 的**位型**经 i64 存储导出——i64 存储已在 round 3 由 A.raw 独立证明正确，
  所以 k1 的读数不受「f64 存储是否可信」影响；
- k2 把「i64 读 → 位重解释 → 转 f32」整条替代链路一次跑通，并**双路导出**（浮点张量 + i32 位型张量），
  两边一致才算存储与回读也一致；
- 源张量保持真实 FP64，目标保持原契约 FP32；`N=4`、`BLOCK=4`、只激活 lane 0，尾部三个 lane 用于哨兵；
- 五个缓冲（`src_f64`、`src_i64`、`out_i64`、`out_f32`、`out_bits`）在 launch **前**与**后**各 dump 一次，
  前置条件不满足（源值错或任一缓冲哨兵在设备上不可见）就以 `PROBE_RC=93` 退出、不出数值结论。

## 4. 实际 launch 配置（本轮实测值，不用 round 3 的估算）

| 项 | k1 | k2 |
| --- | --- | --- |
| grid | `(1,)` | `(1,)` |
| BLOCK | 4 | 4 |
| num_warps / num_stages / shared | 4 / 3 / 0 | 4 / 3 / 0 |
| 编译目标 | `backend=corex, arch=71, warp_size=64` | 同 |
| 每次调用次数 | 1 | 1 |

## 5. 位重解释预检

```
PRE  host struct f64(VALUE)   0xbfe5dcf6e0000000  OK
PRE  host struct f32(VALUE)   0xbf2ee7b7          OK
PRE  host struct f64(SENT)    0xc05ec00000000000  OK
PRE  host struct f32(SENT)    0xc2f60000          OK
PRE  f64 低 29 位尾数         0x0000000000000000  为 0 ⇒ 输入 f32 精确，f64->f32 无舍入
PRE  device view 同址         src_f64.data_ptr = src_i64.data_ptr  SAME
PRE  前置条件                 OK
```

## 6. LAUNCH 前后的完整位型

| 缓冲 | 前 | 后 |
| --- | --- | --- |
| `src_f64` (f64) | `0xbfe5dcf6e0000000 0xc05ec00000000000 0xc05ec00000000000 0xc05ec00000000000` | 同前（未被改写） |
| `src_i64` (i64) | 同上位型 | 同上位型 |
| `out_i64` (i64) | `0xc05ec00000000000 ×4` | **`0x0000000000000000`** `0xc05ec00000000000 0xc05ec00000000000 0xc05ec00000000000` |
| `out_f32` (f32) | `0xc2f60000 ×4` | **`0xbf2ee7b7`** `0xc2f60000 0xc2f60000 0xc2f60000` |
| `out_bits` (i32) | `0xc2f60000 ×4` | **`0xbf2ee7b7`** `0xc2f60000 0xc2f60000 0xc2f60000` |

对照：

| 检查 | 实测 | 期望 | 判定 |
| --- | --- | --- | --- |
| k1 `out_i64[0]` | `0x0000000000000000` | `0xbfe5dcf6e0000000` | **MISMATCH** |
| k2 `out_bits[0]` | `0xbf2ee7b7` | `0xbf2ee7b7` | MATCH |
| k2 `out_f32[0]`（位型） | `0xbf2ee7b7` | `0xbf2ee7b7` | MATCH |
| k1 尾部哨兵 | `0xc05ec00000000000 ×3` | 同 | INTACT |
| k2 尾部哨兵 | `0xc2f60000 ×3`（两路一致） | 同 | INTACT |
| `src_f64` 前后一致 | 是 | 是 | MATCH |

## 7. 编译产物与 IR（确认每条路径最终使用的读取类型）

缓存 19 个文件（3 个 `.so` 运行时件 + 每 kernel 8 件），本地归档合计 119,488 B。

**k1 的读取类型未被替换**，就是原生 f64 读取：

```llvm
%9  = tail call <1 x double> @llvm.bi.load.kop.v1f64(ptr addrspace(1) %0, i32 0, i1 false)
%10 = bitcast <1 x double> %9 to <1 x i64>
%bc = phi <1 x i64> [ %10, %8 ], [ splat (i64 -4503599627370496), %4 ]   ; -inf 的位型，即 other=
tail call void @llvm.bi.store.kop.v1i64(<1 x i64> %bc, ptr addrspace(1) %16, i32 0, i1 false)
```

**k2 的读取类型同样保留为原始 i64 读取**，转换链完整可见：

```llvm
%10 = tail call <1 x i64> @llvm.bi.load.kop.v1i64(ptr addrspace(1) %0, i32 0, i1 false)
%11 = bitcast <1 x i64> %10 to <1 x double>
%13 = extractelement <1 x double> %bc, i64 0
%14 = fptrunc double %13 to float
%28 = bitcast float %14 to i32
tail call void @llvm.bi.stp.vs.pred.i32(i32 %28, ptr addrspace(1) %25, ...)      ; 浮点张量
%42 = bitcast float %14 to <1 x i32>
tail call void @llvm.bi.stp.vs.pred.i32(i32 %43, ptr addrspace(1) %41, ...)      ; i32 位型张量
```

关键点：两条路径都**没有**被优化成「另一种读取」——k1 仍是 `v1f64`，k2 仍是 `v1i64`。
因此本节可以同时支撑两个方向的判读（第 8 节）。

## 8. 判读

**本轮唯一问题的答案：能，且逐位精确。**

同一块 4×8 字节显存，绕开 `v1f64` 读取、改按 i64 原始位型读入后：

- `fptrunc double→float` 输出 `0xbf2ee7b7`，与 CPU 精确位型逐位相等（输入 f32 精确 ⇒ 本应无舍入）；
- 浮点通道与 i32 位型通道两条导出互相印证，尾部三个 lane 保持 `0xc2f60000`，源张量零改动；
- 编译产物里最终读取类型仍是 `llvm.bi.load.kop.v1i64`，即**替代链路不是靠优化器换读写存活的**。

**附带把 round 3 的悬案关闭**：k1 用「已证明正确的 i64 存储 + launch 前哨兵基线」，
在**未被替换**的 `v1f64` 读取下读出全 0 ⇒

> 零值出在原生 typed FP64 读取本身，不是 `fptrunc`（k2 已证 `fptrunc` 正确），
> 也不是掩码/存储/回读（k1 尾部哨兵完好、前基线在案）。

round 3 的 V2 也随之消解：round 3 里 A 的 f64 输出 4 lane 全 0，与 `k_a.llir` 里
「只有 `(tid & 255) == 0` 向 index 0 写一次」冲突，现可解释为 f64 的 `store.kop.v1f64`
未按掩码收敛、把同一个（零）值铺满 tile——与本轮 k1 走 i64 存储后尾部完好的对比一致。

## 9. 与后端能力声明的一致性（新增旁证）

`src/flaggems_vllm/runtime/backend/_iluvatar/__init__.py` 中：

```python
vendor_info = VendorDescriptor(vendor_name="iluvatar", ..., fp64_enabled=False)
```

即该后端**自己就声明了不支持 FP64**（其余 9 个非 NVIDIA 后端同样写 `False`；
`device_finder.py:56` 把它读成 `support_fp64`）。这与实测「f64 读取返回 0」方向一致，
说明它不是一次孤立的 lowering 退化，而是**已声明的能力缺失**还没有被算子侧尊重——
算子仍然把 fp64 通道裁下去执行，且不报错、静默产出 0。

因此修复的性质应当表述为「在 `_iluvatar` 内为 fp64 通道提供位型等价实现，或显式拒绝」，
而不是「绕开某个编译器 bug」。

## 10. 替代链路作为候选：成立条件与接入方案

**成立（数值 + 编译路径双条件都满足），保留为待回归的后端局部候选方案。** 但有一步必须说清：

`tests/test_batch_shard.py` 取算子用的是**模块属性**，不是顶层名：

```python
from flaggems_vllm.ops import batch_shard as impl     # 第 23 行
result = impl.gather_sampler_output(...)              # 第 342 行
```

而后端覆盖机制只覆盖**包顶层命名空间**：

```python
# src/flaggems_vllm/__init__.py
from flaggems_vllm.ops import *
runtime.replace_customized_ops(globals())      # 只写 globals()，即 flaggems_vllm.<name>
# get_customized_ops(): inspect.getmembers(_state.ops_module, inspect.isfunction)
```

结论：**只往 `_iluvatar/ops/` 里加一个同名 `gather_sampler_output`，optest / benchmark 的子 kernel 命不中**
——`impl.gather_sampler_output` 仍指向 `flaggems_vllm.ops.batch_shard` 里的通用实现。
两种落点：

| 方案 | 形态 | 是否在 `paths.allowed` 内 | 代价 |
| --- | --- | --- | --- |
| A（推荐） | 在 `ops/batch_shard.py` 末尾加一行 `runtime.replace_customized_ops(globals())`，使该模块自身命名空间也参与覆盖；vendor 实现放 `_iluvatar/ops/batch_shard.py` 并导出同名函数 | 否（公共文件，1 行，vendor 中立） | 需先登记授权；对其它后端无行为变化（无同名 vendor 实现时不改动） |
| B | 在 `_iluvatar/ops/__init__.py` 里 `import flaggems_vllm.ops.batch_shard as _bs; _bs.gather_sampler_output = gather_sampler_output` | 是（只改 `_iluvatar/`） | 属于对公共模块属性的隐式副作用，需调用方检查，风格上不推荐 |

**本轮不实施任何一种**：A 触碰公共 `ops/`，按规则提交授权申请；B 虽在授权目录内，但它是「用后端去改写公共模块」，
属于需要先有调用方检查结论的改动，留给修复轮决定。

实现形态（供修复轮参考，均有本轮证据支撑）：

- fp64 载荷是**纯搬运**语义（pack/unpack 不做算术）⇒ 按 `int64` 位型读写即可；
  i64 读（round 3 A.raw、本轮 k2）与 i64 写（round 3 A.raw、本轮 k1）两条路径已分别独立验证；
- 若目标通道是 f32，则用本轮 k2 形态：`i64 load → bitcast f64 → fptrunc → f32 store`，已证逐位精确；
- 无论哪种形态，都**不得**在 fp64 通道继续调用 `v1f64` 读写，也不得静默返回 0。

## 11. 残余不确定

1. 本轮只测了 4 元素、单 lane 激活的极小 kernel；真实用例是 513×1025 级别的 tile，
   多 wave、多 tile、`BLOCK_SIZE` 更大时的行为**未验证**，候选方案必须回归 optest。
2. fp64 的 `store.kop.v1f64` 是否确实不按掩码收敛，本轮只有间接对照（k1 走 i64 存储后尾部完好），
   没有单独一条 kernel 直接观测，属推断而非实测。
3. `fp64_enabled=False` 是否在某处已被用来跳过用例或降级，本轮只确认了 `support_fp64` 的赋值点，
   没有穷举其使用方——修复轮需要补一次调用方检查。
4. 本轮未跑 optest，正式验收仍只用 `/flagos/bin/flagos-optest`。

## 12. 证据指针（受控归档，未入库）

| evidence_id | 文件 | 字节 | sha256 |
| --- | --- | --- | --- |
| `ev-r22-probe-log` | `round22/probe.log` | 10,450 | `e29363cc0fdd9be6508efd73a6200966a34f7bda4a363c7d090681e1ca997171` |
| `ev-r22-probe-src` | `round22/probe_r22.py` | 12,787 | `b9fdf00341273ad52f57681812b72eae361c6c3c88a5ca359ff9840692693420` |
| `ev-r22-run-sh` | `round22/run.sh` | 463 | `5ead5c44067b4a6ef7ff9b8cf80d788bd324d09173e737cf6dfc3640aeab7d1a` |
| `ev-r22-ir-k1-llir` | `round22/triton_cache/NSHV…/k1_native_f64_load_then_bitcast.llir` | 3,437 | `98549dac75ee77fc4c17909154ef198a71645134e6be79ce614d20c0bc8ac56e` |
| `ev-r22-ir-k2-llir` | `round22/triton_cache/V6QF…/k2_raw_i64_load_then_bitcast.llir` | 5,520 | `8a1f14c2ccd794855207ad12c6eaa2a85a45a2c58d0fb6ae53a0c9b47db8f93f` |
| `ev-r22-bin-k1` | `round22/triton_cache/NSHV…/k1_native_f64_load_then_bitcast.cubin` | 3,144 | `38c122a42a73b80ab6d6a7684c9680a092b4564b7702278b6605fa2da79b2432` |
| `ev-r22-bin-k2` | `round22/triton_cache/V6QF…/k2_raw_i64_load_then_bitcast.cubin` | 3,496 | `0b7f598791e804915f6709d8cf18d31e46da2a27e330056f7205114643572cd4` |

目录内其余文件（ttir/ttgir/source/json/asm 与 3 个运行时 `.so`）留在同一归档，
逐文件哈希见 `R-iluvatar-gso-corex440-004.json` 的 `ev-r22-artifacts` 备注；不折算成单一哈希。
