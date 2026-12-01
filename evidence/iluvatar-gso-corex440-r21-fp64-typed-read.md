# round 3 实录：FP64 偏差落在哪一段（原始读取 / typed load / 转换 / 存储回读）

本文件是**脱敏转录**。原始 `probe.log`、脚本与 triton 编译产物留在受控归档，本仓库只存指针与 `sha256`。
主机名、设备 UUID、堡垒机标识不出现；容器内路径用 `<FG_REPO>` / `<PROBE_DIR>` / `<CACHE>` 占位。

- 时间：2026-11-30T12:08:23Z → 12:08:31Z（UTC），wall 8 s；本地 +08:00 20:08
- 环境：COREX 4.4.0（`IX-ML` 与 `Driver Version` 均为 4.4.0，内核模块 `version` 4.4.0，`/usr/local/corex → corex-4.4.0`）；
  镜像 `flagos-runtime-iluvatar-corex4.4.0:2.1.2`，Id `sha256:eef087a8…`，digest `sha256:cbb57608…`；
  python 3.12.13 `/flagos/bin/python3`、torch 2.7.1、triton 3.6.0（`/opt/flagtree`）、flag_gems 5.3.5、
  flaggems_vllm 0.0.0（`<FG_REPO>/src`）
- checkout：FlagGems-vllm `117c0534320c8501e9b099447453d8e059204320`，**未改动**（本轮只写源码树外脚本）
- 容器：`private=false`，只映射 `/dev/iluvatar6` 与 `/dev/itrctl`，`--network host`，`shm 8g`，`<DATA>:/work`；
  容器内该卡为逻辑 0，回读 uuid 与物理卡 6 一致；物理卡 7 全程未用

## 1. 运行方式（唯一入口，未用 optest）

```
timeout --kill-after=5s 180s \
  env PYTHONPATH="/opt/flagtree:<FG_REPO>/src:<FG_REPO>" \
  /flagos/bin/python3 -u <PROBE_DIR>/probe_r21.py
```

`PROBE_RC=0`、`EXEC_RC=0`；一个设备进程、三次极小 kernel 调用、profile 0；结束后容器内无残留
python/triton 进程，容器已删除，物理卡 6 回到 `68 MiB / 0 %`。

## 2. 位重解释接口预检（先做，再取数）

```
[chk] struct.pack d/f 可用；EXPECT_F64_BITS=0xbfe5dcf6e0000000 EXPECT_F32_BITS=0xbf2ee7b7
[chk] value f64=-0.6832231879234314  f32=-0.6832231879234314（f32 位型回读 -0.6832231879234314）
[chk] cpu f64->int64 view ok=True bits=0xbfe5dcf6e0000000
[chk] cpu f64->f32 cast bits=0xbf2ee7b7 expect=0xbf2ee7b7
[chk] device f64->int64 view ok (reinterpret, no copy) ptr_equal=True
```

**本轮新增事实**：该输入是 **f32 精确**的（`0xbfe5dcf6e0000000` 的低 29 位尾数为 0）。
原因是 benchmark 造数走 `torch.randn(shape, generator=g)`（默认 float32）再 `.to(torch.float64)`，
所以 FP64 用例的输入其实是 float32 加宽而来。推论：`f64→f32` 在这里**没有舍入**，
正确实现的输出位型必须**逐位等于** `0xbf2ee7b7`；任何偏差都不是"精度/舍入"问题。

## 3. 实际 launch 配置（不是 round 2 的估算值）

| kernel | grid | BLOCK | num_warps | num_stages | num_ctas | shared | n_regs | n_spills | reqntid |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A `raw_i64 + typed_f64` | (1,) | 4 | 4 | 3 | 1 | 0 | 4 | 0 | 128 |
| B `f64→f32` | (1,) | 4 | 4 | 3 | 1 | 0 | 7 | 0 | 128 |
| C `const -0.5` | (1,) | 4 | 4 | 3 | 1 | 0 | 3 | 0 | 128 |

缓冲 4 元素（仅下标 0 有效），掩码 `offs < 1`，哨兵 `-123.0`（f32/f64）、`-123`（i64）。

## 4. 三条路径的完整位型对照

```
[launch] A raw_i64+typed_f64 grid=(1,) BLOCK=4 meta={'num_warps': 4, 'num_stages': 3, 'num_ctas': 1, 'shared': 0, 'n_regs': 4, 'n_spills': 0}
[launch] B f64->f32          grid=(1,) BLOCK=4 meta={'num_warps': 4, 'num_stages': 3, 'num_ctas': 1, 'shared': 0, 'n_regs': 7, 'n_spills': 0}
[launch] C const -0.5        grid=(1,) BLOCK=4 meta={'num_warps': 4, 'num_stages': 3, 'num_ctas': 1, 'shared': 0, 'n_regs': 3, 'n_spills': 0}

[buf] out_A_raw_i64  dtype=int64 n=4
  [0] 0xbfe5dcf6e0000000
  [1] 0xffffffffffffff85
  [2] 0xffffffffffffff85
  [3] 0xffffffffffffff85
[buf] out_A_typed_f64 dtype=f64 n=4
  [0] 0.0  0x0000000000000000
  [1] 0.0  0x0000000000000000
  [2] 0.0  0x0000000000000000
  [3] 0.0  0x0000000000000000
[buf] out_B_f32 dtype=f32 n=4
  [0] 0.0     0x00000000
  [1] -123.0  0xc2f60000
  [2] -123.0  0xc2f60000
  [3] -123.0  0xc2f60000
[buf] out_C_f32 dtype=f32 n=4
  [0] -0.5    0xbf000000
  [1] -123.0  0xc2f60000
  [2] -123.0  0xc2f60000
  [3] -123.0  0xc2f60000

[cmp] A.raw_i64   got=0xbfe5dcf6e0000000 want=0xbfe5dcf6e0000000 equal=True
[cmp] A.typed_f64 got=0x0000000000000000 want=0xbfe5dcf6e0000000 equal=False
[cmp] B.f32_bits  got=0x00000000         want=0xbf2ee7b7         equal=False
[cmp] B.f32_value got=0.0                want=-0.6832231879234314 equal=False
[cmp] C.const     got=0xbf000000         want=0xbf000000         equal=True
[cmp] tail_sentinels_intact=False
```

| 结论项 | 判定 |
| --- | --- |
| 原始 64 位整数搬运（同地址、同 8 字节） | **正确**，位型逐位相等，尾部哨兵完好 |
| C：f32 掩码存储 + 回读 + 观察路径 | **正确**，`-0.5` 精确落位，其余 3 个 lane 保持哨兵 |
| B：f64 load → `fptrunc` → f32 存储 | **错误**，写出 `0x00000000`；其尾部哨兵完好 ⇒ 掩码与 f32 存储无害 |
| A：f64 typed load → f64 存储 | 输出全 0（见 §6 的独立性问题） |

## 5. 编译产物（实际拉取的 IR，不是推测）

`target triple = "bi-iluvatar-ilurt"`，产物含 `*.ttir / *.ttgir / *.llir / *.source / *.cubin / *.json`（`*.asm` 为 0 字节）。

**k_b（f64→f32）关键行**

```llvm
%9  = tail call <1 x double> @llvm.bi.load.kop.v1f64(ptr addrspace(1) %0, i32 0, i1 false)
%15 = fptrunc double %12 to float
%27 = bitcast float %15 to i32
%28 = tail call i32 @llvm.bi.slb.shfl.idx.b32.i32(i32 0, i32 0)
tail call void @llvm.bi.stp.vs.pred.i32(i32 %27, ptr addrspace(1) %24, i32 %28, i32 %30, i32 0, i1 %26)
```

**k_c（常量 -0.5）关键行**

```llvm
tail call void @llvm.bi.stp.vs.pred.i32(i32 -1090519040, ptr addrspace(1) %16, i32 %19, i32 %21, i32 0, i1 %18)
```

`-1090519040 = 0xBF000000`。**k_b 与 k_c 的存储是同一个 `stp.vs.pred.i32` 掩码标量存储**，只有被存的值不同
⇒ C 正确就把"存储 + 地址重广播 + 掩码 + 回读"整段摘干净，B 的 0 只剩"load 结果"或"fptrunc"两个输入。

**k_a（raw i64 与 typed f64）关键行**

```llvm
%11 = tail call <1 x i64>    @llvm.bi.load.kop.v1i64(ptr addrspace(1) %0, i32 0, i1 false)
tail call void @llvm.bi.store.kop.v1i64(<1 x i64> %13, ptr addrspace(1) %18, i32 0, i1 false)
%21 = tail call <1 x double> @llvm.bi.load.kop.v1f64(ptr addrspace(1) %1, i32 0, i1 false)
%23 = phi <1 x double> [ %21, %20 ], [ splat (double 0xFFF0000000000000), %19 ]
tail call void @llvm.bi.store.kop.v1f64(<1 x double> %23, ptr addrspace(1) %26, i32 0, i1 false)
```

两个 load 是**同一族 intrinsic 的两种类型特化**（`v1i64` / `v1f64`），地址同为基址 + 0、判据同为
`(tid & 3) == 0`。实测 i64 版本逐位正确、f64 版本为 0 ⇒ 差异在**类型特化**上，不在指针、偏移或掩码。

## 6. 判读与残余不确定

**判读**：`C` 通过 ⇒ 输出/观察路径无恙；`A.raw_i64` 通过 ⇒ 地址、掩码、8 字节搬运无恙；
`B` 经**与 C 同一条** f32 掩码存储仍是 `0x00000000` ⇒ 零值来自 `fptrunc` 的输入，即 **typed FP64 load 的返回值**。
补充 IR 侧论证：`-0.68322…` 既非次正规数也不受 `nvvm-reflect-ftz` 影响，正确的 `fptrunc double→float`
不可能产出 `+0.0`，所以 fptrunc 的入参本身已经是 0。

**结论（本轮唯一收敛点）**：偏差发生在 **typed FP64 读取**——`llvm.bi.load.kop.v1f64` 读同一地址返回 0；
不是原始读取、不是 `to(tl.float32)` 转换、不是掩码/存储/回读。

**残余不确定（必须与本结论分开读）**：
`out_A_typed_f64` 的 4 个 lane 全变 0，而 `k_a.llir` 显示只有 `(tid & 255) == 0` 的线程向 **index 0** 写一次。
这有两种解释：① f64 的 `store.kop.v1f64` 未按掩码收敛，把同一个（零）值铺满整个 4 元素 tile；
② f64 的 `torch.full` 哨兵在设备上根本没生效（探针未在 launch 前 dump 该缓冲，无法区分）。
因此 **A 的 f64 存储只被间接支持**；`tail_sentinels_intact=False` 正是这条未决项的记录，不是新结论。
B 的结论不依赖该路径（B 的存储是 f32，且与 C 同型、C 已验证），所以上面的收敛点仍然成立。

**探针缺陷（记为 V2）**：`out_A_typed_f64` 缺一次 launch 前 dump。"非零哨兵"只对 f32/i64 缓冲做了事后可见性验证。

**补记（round 4 静态核对后追加，上文原始判读保留不改）**

上文「结论（本轮唯一收敛点）」把二选一写成了单一归因，按 round 4 的静态核对结果更正如下：

1. `B` 得 `0x00000000` 只能推出「`fptrunc` 的**输出**为 0」，即在 `llvm.bi.load.kop.v1f64`
   与 `fptrunc` 之间至少有一处出错，**不能单独判给读取侧**。上文「零值来自 fptrunc 的输入」
   多走了一步——这一步需要先证明 `fptrunc` 承认的入参非零，而该入参恰恰没有独立观测点。
2. 上文结论的主要经验支撑是 `out_A_typed_f64`，但它按 V2 没有 launch 前基线，
   且 4 lane 全 0 与 `k_a.llir`「只有 `(tid & 255) == 0` 写 index 0」冲突。
   在这种冲突未消之前，它不能作为「load 返回 0」的独立证据。
3. 因此本轮可成立的表述是：**typed FP64 读取是首要嫌疑，尚未排除 `fptrunc`，也尚未排除
   该缓冲的写入/观察**。round 4 的两条 kernel（原生 f64 load → bitcast → i64 存储回读；
   i64 load → bitcast f64 → trunc f32）正是为把这两者分开而设计。
4. 原始位型数据、IR 摘录与 `tail_sentinels_intact=False` **全部保留**，不作修改；
   本节只修正解释强度，不推翻任何已测数值。

## 7. 与 round 1 / round 2 的对应

- round 2：真实用例 `_pack_logprobs_kernel` 写出 `0.0`，尾部哨兵未破 ⇒ f32 掩码存储正常（与 C 一致）；
- 本轮：同一地址的 64 位整数搬运正确、f64 typed 读取为 0 ⇒ 与"只有 logprob 载荷落 0、ids 通道正确"完全吻合；
- 平台侧旁证：生成输入时 torch 告警 `Limited support for torch.double ... Copy.cu:412`。

## 8. 证据指针（受控归档，未入库）

| evidence_id | 文件 | 字节 | sha256 |
| --- | --- | --- | --- |
| ev-r21-probe-log | `probe.log` | 6,535 | `d67a1fd658137f728310975d3fecbbae329efacdfbe3159a306953abfed277ff` |
| ev-r21-probe-src | `probe_r21.py` | 11,089 | `aa047aa8b8b76a31bdee8b5d72446294fcf3c3eb35e1805924609267a32f8ea8` |
| ev-r21-run-sh | `run.sh` | 411 | `00cbea873fc17dc32f5dda82365a46b4ec17091638ca74af7c9ce69ad6b4541d` |
| ev-r21-ir | `triton_cache/`（3 个 kernel × ttir/ttgir/llir/source/cubin/json，128,984 B） | — | 见逐文件清单 |
