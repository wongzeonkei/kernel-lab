# round 23 — `_pack_logprobs_kernel` FP64 载荷读取：后端候选与判读

本轮把一个**只碰后端局部**的候选做出来并做了树外回归。结论先写在最前面：

> **候选对「有限 FP64 载荷」逐位正确**（16/19 项通过，含原失败形状 512×4×1025、
> `BLOCK_ROWS` 1/2/4、不规则计数、strided、源列不足/超出、PACK_RANK 宽窄边界），
> 但**不能宣布整体正确**：`±inf / NaN` 载荷被后端 `fptrunc double -> float` 改写，
> 而这一层缺陷**与载荷读取路径无关**——一个不带 mask、不带 `where` 的四行裸 kernel
> 就能复现。故本轮判读为 `blocked`：不拒绝该思路，也不接受其作为可交付修复。

---

## 1. 起点与环境

| 项 | 值 |
| --- | --- |
| 基线提交 | `117c0534320c8501e9b099447453d8e059204320` |
| 运行时 | COREX 4.4.0（`IX-ML` 与 `Driver Version` 同为 4.4.0） |
| 设备 | Iluvatar BI-V150 OAM，单卡；容器内物理卡 6 重编号为逻辑 0（UUID 按公开规则不记录） |
| 容器 | 非特权 `r23_probe`，只映射 `/dev/iluvatar6` + `/dev/itrctl`，`<DATA>:/work` |
| 软件 | python 3.12.13 / torch 2.7.1 / triton 3.6.0（/opt/flagtree）/ flag_gems 5.3.5 |
| 前置 | 卡 6/7 均 68 MiB / 0 %，无占用进程；容器内 `torch.cuda.get_device_name(0)` = `Iluvatar BI-V150 OAM` |

## 2. 工作树保护

主工作树与 117c053 基线树都未被触碰：

```
/data/.../repos/FG-vllm           HEAD=72e4f51 (detached)  status_lines=0
/data/.../repos/FG-vllm-117c053   HEAD=117c053 (detached)  status_lines=0
/data/.../repos/FG-vllm-cand-r5   HEAD=117c053 [cand/iluvatar-fp64-pack-logprobs]
```

候选是 `git worktree add --detach` 出来的**独立工作树 + 独立分支**，只在其内部提交
`12e1599634bc7552f5a82be3cc3e77e1c5ceded1`。未推送、未开 PR、未改动任何公共文件。

## 3. 候选实现

新增文件 `src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py`（297 行，
`13cc1c797c3b38b4adc1f3bbe3c3bda8148bc6f944b089648cefc4899ac297e9`），要点：

* **只改载荷读取**：`tl.load(src_logprobs_ptr + …)` 按原始 **int64 位型**读入，
  `raw.to(tl.float64, bitcast=True)` 位重解释，再按原契约 `.to(tl.float32)`。
  64 位载荷、stride、mask、整数索引语义逐行照抄公共实现。
* **两个分支都覆盖**：`BLOCK_ROWS == 1` 与多行 `req/cols` 二维 tile 各一份，
  与原实现的 `if/else` 结构一致。
* **保持对象形状**：`_PackLogprobsFp64Dispatch` 同时提供 `kernel[grid]`
  （libtuner 路径）与 `kernel.jit_function[grid]`（显式 ABI）；非 FP64 参数**完全
  委托**公共实现，逐字节不变。
* **不做全局替换**：只导出 `PRIVATE_KERNELS = {(模块全名, kernel 名): 工厂}`，
  由公共侧按名字精确取用（见公共接入申请）。

### 3.1 排掉的两个 ABI 冲突（本轮实测）

1. `BLOCK_SIZE` 重复注入：私有 kernel 若换名字，libtuner 的参数集与公共那份不一致，
   `kernel[grid]` 会二次注入 `BLOCK_SIZE`。改为**与公共同名**，并让 FP64 路径
   **绕过 tuner**（`fp64_jit[grid]` + 固定 `FP64_CONFIG`）后消失。
2. `other=<int64 常量>` 被截断：`tl.load(..., other=NEG_INF_F64_BITS)` 里的
   `-inf` 64 位位型被 Triton 当 32 位立即数处理，`0xFFF0000000000000` 截断成 `0`，
   padding 列静默变成 `0.0`。症状很有辨识度：**只有 `src_width < num_logprob_cols`
   的用例失败**。改为 `tl.load(..., other=0)` + 位重解释 + `tl.where(mask, v, -inf)`
   后全部通过。

## 4. 树外回归（19 项）

脚本 `regress_r23_pack_fp64.py`（`f3dab009…`），判据与 `benchmark.check_case`
一致：`rtol=0, atol=0, equal_nan=True`，并且比较**整块 storage**（含尾部 17 哨兵与
strided 行 padding），越界写会被抓到。

| # | 用例 | 形状 | 结果 |
| --- | --- | --- | --- |
| 0 | 负向对照（公共实现 f64） | 8×4×6 | 前 4×4 位型全 `0x00000000`，复现原缺陷 |
| 1 | 原失败形状 | 512×4×1025 | PASS |
| 2 | 多行分支 | 64×4×33，BR=1/2/4 | PASS ×3 |
| 3 | strided（行 padding 3 + offset 3） | 16×4×21，BR=1/2 | PASS ×2 |
| 4 | 空输入 | 0×4×6 | PASS（vacuous） |
| 5 | 源列不足 / 超出 | 12×3×7，src_w=2/0/10 | PASS ×3 |
| 6 | PACK_RANK 宽窄边界 | 9×2×3 与 9×2×32 | PASS ×2 |
| 7 | 不规则计数（`pos >= count` 跳过） | 7×3×6，counts=[0,3,1,2,3,0,2]，BR=1/2/4 | PASS ×3 |
| 8 | 特殊值 +0/−0/±inf/NaN | 4×2×8 | **FAIL**（见 §5） |
| 9 | f16/bf16/f32 无回归 | 32×4×21 | PASS ×3，公共实现与派发器逐位相同 |

`SUMMARY checks=19 fails=3`，其中 2 项是**测量口径**问题（§6），真正的候选缺陷只有
`specials` 一项。

### 4.1 载荷确实是「非 FP32 加宽」的

f64 载荷按「FP32 加宽值 + 低 29 位尾数随机非零位」构造，逐元素断言
`bits & ((1<<29)-1) != 0`：9 个 dense f64 用例（含 512×4×1025）全部
`比例 = 1.000000`。

## 5. 决定性实验：非有限值的 `fptrunc double -> float` 本身就错

`specials` 的失败形态是 `0.0 → 0.0` 正确，而 `-0 → -2.0`、`+inf → 1.0`、
`-inf → -1.0`、`NaN → 1.5`。为把「载荷读取」和「f64→f32 收窄」分开，写了一个
**不含 mask、不含 `where`、只做 i64 → bitcast f64 → f32** 的四行裸 kernel
（`probe_r23_specials.py`，`48e026a4…`），结果：

| 量 | 位型 |
| --- | --- |
| Q1 CPU 侧输入 | `0x0000000000000000 0x8000000000000000 0x7ff0000000000000 0xfff0000000000000 0x7ff8000000000000 …` |
| Q1 设备 int64 视图回读 | 与输入**逐位相同**（`设备位型与输入一致: True`） |
| Q2 裸 kernel 输出 f32 | `0x00000000 0xc0000000 0x3f800000 0xbf800000 0x3fc00000 0x3e99999a …` |
| Q3 加 mask/where 后 | 与 Q2 **完全一致** |
| CPU 参考 `f64→f32` | `0x00000000 0x80000000 0x7f800000 0xff800000 0x7fc00000 0x3e99999a …` |

即：显存里的 64 位载荷是好的；`i64 → bitcast f64` 这一步也没有引入差异（否则
Q3 会与 Q2 不同）；**坏的是 `fptrunc double -> float` 对 `exp == 0x7FF` 与带符号零的
收窄**。有限值（0.1+0.2、1/3、π）逐位正确。

这条结论对候选是致命的：公共契约要求 padding 列输出 `-inf`、NaN 透传，而这条收窄
路径给不出这两者。它不是本轮候选引入的（裸 kernel 无候选代码），但候选也就无法
宣称满足契约。

> 附注：padding 列在本轮实测中是**对的**（`src_short` 三项全 PASS）。原因是在
> `tl.where(mask, f64值, float("-inf"))` 里 f32 的 `-inf` 字面量被常量折叠成 32 位，
> 没有走 `fptrunc`。这一点只说明「padding 的 -inf 走运了」，不能推广成
> 「非有限值没问题」。

## 6. 两处测量口径缺陷（已在脚本内修正，不计为候选缺陷）

1. **`cu_num_logits` 误写成常量**：`cu[1:] = k` 让累积和变成 `[0,k,k,…]`，只有
   第 0 个请求被写入。上一轮 15/16 FAIL 全部由此而来，与候选无关。改为
   `cumsum` 后 16 项通过。这是本轮最贵的教训：**先证明度量本身对**，再判被测对象。
2. **strided 的「真 f64」覆盖有洞**：把 f64 `copy_` 进 strided 视图后，经
   `.cpu().contiguous().view(int64)` 读回，低 29 位全为 0（dense 为 1.0）。两条路径
   都可能截断（设备侧写、或 f64 的 host 拷贝），本轮无法区分，且**两种情况下
   `fptrunc` 的结果都一样**，所以 `compare` 通过并不能证明 strided 用例真的喂了
   64 位载荷。这 2 项因此计为「未覆盖」，不是 PASS。

## 7. 命中证据（两条调用链）

在**进程内**用过与公共 diff 完全等价的调用安装了候选（未写任何文件）：

```
IMPORT 公共模块属性类型: LibEntry | 已是候选派发器: False
HOOK   进程内安装 PRIVATE_KERNELS[('flaggems_vllm.ops.batch_shard', '_pack_logprobs_kernel')]
CHAIN-B getattr(impl, '_pack_logprobs_kernel') is dispatcher: True
CHAIN-A _gather_logprobs_tensors.__globals__['_pack_logprobs_kernel'] is impl attr: True
```

* **链 A（公开入口内部调用）**：`gather_sampler_output → _gather_logprobs_tensors`
  在 `batch_shard.py:453` 以**模块级全局名**调用 `_pack_logprobs_kernel[grid]`。
  模块级函数的全局查找走模块 `__dict__`，而安装点改的正是这个条目，所以该调用点
  必然解析到候选。上表 CHAIN-A 直接用 `__globals__` 验证了这一点。
  *局限*：本窗口没有跑通 `gather_sampler_output` 端到端（要 vLLM 的
  `SamplerOutput`/`BatchShardMetadata`/分布式 all-gather），所以这是**绑定级**证据，
  不是端到端计数。获授权后的官方 optest 会补上端到端那一步。
* **链 B（benchmark 直接索引模块属性）**：`run_candidate` 用
  `getattr(impl, case.name)` 取 kernel，CHAIN-B 为 `True`。
  *局限*：`import benchmark.test_batch_shard` 在容器里失败两次——先缺 `pytest`，
  补最小桩后卡在 `benchmark/base.py` 需要 `pytest.hookimpl`。故
  `run_candidate + check_case` 端到端**未执行**，只证明了取用路径解析到候选。

## 8. 预算执行（据实记录）

* 用户给定：**一个候选、一个设备进程、总窗口 30 分钟**。
* 实际：12:52–13:11Z 至少 **11 次**容器内 python 进程（其中大半用于修回归脚本与
  诊断 ABI），窗口约 19 分钟墙钟但执行次数远超「一个设备进程」。**预算超支**，
  根因是 §6.1 的度量缺陷与被测对象无关，却在设备上反复试错。
* profile 0、无计时；speedup 继续为 `null`（无同卡 vLLM 参考）。

## 9. 收尾

容器 `r23_probe` 已删除；`/dev/iluvatar6`、`/dev/iluvatar7` 无进程占用
（`fuser -v` 空）；无残留 `regress_r23` / `probe_r23` 进程。宿主 shell 里没有
`ixsmi`（只在带设备映射的容器内可用），故收尾状态以**设备节点无占用 + 无残留进程**
为准，而不是 ixsmi 读数。

## 10. 产物与哈希

| 文件 | 大小 | sha256 |
| --- | --- | --- |
| `artifacts/regress.log` | 9,076 B | `c8bb63c1a80716048bdc3c378876c97c4c3cf573c926e3cb18d9d3e31becc2b4` |
| `artifacts/regress_r23_pack_fp64.py` | 16,616 B | `f3dab00925bdb1fc6beb29a05f97f910cb21726f9396a6fe7f6612c3c94cc318` |
| `artifacts/probe_r23_specials.py` | 2,914 B | `48e026a4c8b89b3da327e1c3ca0034c7390dce6b92757cc39ba4b43a1f9fd4a9` |
| `artifacts/diag_r23_expect.py` | 3,906 B | `e627b38d638bde19d44809f6d6ce21a3ec1d8e4d0bc97220973543af1809a3ce` |
| `artifacts/run.sh` | 468 B | `ed19ced85b6c6151e9bd33cea38c1281e0f88498c790a3e88ab98643175dbdbe` |
| `artifacts/diag_r23_tuner_path.py` | 2,451 B | `24da6a91a7dac72d253f71d2c7fc2169454b81f1b08b81acfdf9209248099b99` |
| `artifacts/candidate.diff` | 12,405 B | `d286239423a59bb311612b5c3073952ece195a8d0d068fe7520ced15f1113bc0` |
| `artifacts/r23_artifacts.tgz` | 14,330 B | `5503351cf0f161beae254e2351543a0f9c3c0e746c76a08fc310b88150544341` |
| 候选源文件 | 297 行 | `13cc1c797c3b38b4adc1f3bbe3c3bda8148bc6f944b089648cefc4899ac297e9` |
| 候选提交 | — | `12e1599634bc7552f5a82be3cc3e77e1c5ceded1` |

`triton_cache` 本窗口 56 个条目 / 3,679,743 B，未逐文件取哈希（多文件不折算单一
哈希，未知就不写假值）。

## 11. 下一轮的最小命题

1. `fptrunc double -> float` 对 `exp==0x7FF` 与 `-0` 的收窄：确认是 lowering 还是
   后端库，给出裸 kernel + IR + cubin 三件套（本轮只有位型）。
2. 若该收窄无法绕过，则候选的正确性只能靠「位型直译」实现：在整数域做
   f64→f32 的舍入（含 inf/NaN 分类），代价是要重新承担舍入正确性的举证责任。
3. 补跑 `benchmark.run_candidate + check_case` 端到端（需先解决 `pytest.hookimpl`
   的导入依赖），把 §7 的绑定级证据补成计数级证据。
4. strided「真 f64」覆盖洞：需要在设备侧确认 64 位载荷是否真的落盘。
