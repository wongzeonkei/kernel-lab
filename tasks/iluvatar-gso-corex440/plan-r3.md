# round 3 单决策排障计划：FP64 logprob 通道为什么写出 0.0

本文件只服务**下一轮**，不是结论。结论见 round 1 / round 2 记录。
预算、停止条件写在这里是为了下一轮开始时不必重新商量边界。

## 1. 已确认的失败阶段（可直接引用，不必重测）

| 项 | 已确认内容 | 依据 |
| --- | --- | --- |
| 用例 | `_pack_logprobs_kernel`，`n=1 k=1 c=1`，`scenario=dense`，`dtype=torch.float64` | round 1 失败节点；round 2 复现 |
| 失败门限 | benchmark 的 `check_case`，`rtol=0 / atol=0 / equal_nan=True` | round 1 堆栈 |
| 输入 | H2D 后设备回读与 CPU 值逐位相等，dtype 仍是 `float64` | round 2 `[1] upload_equal probs=True` |
| 期望 | 独立重建 == `case.expected`，`probs[0]=-0.6832231879234314` | round 2 `[2] expected_equal_indep True` |
| 输出初值 | 执行前该槽位是哨兵 `-123.0` | round 2 `[2] output_initial` |
| 输出终值 | 执行后 `0.0`；ids 通道 `[23645, 6419]` 正确；两块存储尾部 17 个哨兵完好 | round 2 `[3]` |
| 结论 | 该槽位**被写过**（排除掩码未命中），写进去的是 `0.0` | round 2 `[V]` |

## 2. 尚未排除的解释（三条，互斥）

| 编号 | 解释 | 若成立会观察到 |
| --- | --- | --- |
| H-A | `tl.load(..., other=-inf)` 对 `float64` 指针的读取本身返回 `0`（指针/步长/对齐或平台 FP64 读路径问题，`src_mask` 为真时也会走这条路） | load 后立刻 store 到 f64 输出仍是 `0.0`，且与是否 cast 无关 |
| H-B | load 正确，`logprobs.to(tl.float32)` 的降位路径返回 `0` | load 后 store 到 f64 输出是 `-0.6832…`，而 cast 后 store 是 `0.0` |
| H-C | 两者单独都正确，但真实 kernel 内部走了别的分支（`PACK_RANK` / `BLOCK_SIZE` / `pos` 计算），把该槽位改写成 `0.0` | 最小 kernel 两条路径都正确，而真实 kernel 仍错 |

明确不采纳的三条（round 2 已排除或证据不足）：输入构造/上传拷贝错误、期望构造错误、mask 未命中。
也**不**把绝对值/相对误差、编译器缺陷、平台不支持 FP64、mask 写错当作结论——这些目前都只是候选解释或旁证。

## 3. 最小判别实验（round 3 唯一决策）

一个探针脚本、一个设备进程、同一份输入（`seed=19`，`n=k=c=1`，dense，`float64`），三条路径各执行一次：

| 路径 | kernel 行为 | 输出 dtype |
| --- | --- | --- |
| (a) `load_f64` | `tl.store(out, tl.load(src + off, mask=True, other=-inf))` 直接存 | `torch.float64` |
| (b) `load_f64_cast_f32` | 同 load，`to(tl.float32)` 后再存 | `torch.float32` |
| (c) `constant_zero` | 不 load，直接存 `0.0`（负对照，验证 store 路径与哨兵回读本身可用） | `torch.float32` |

判读用**位模式**（`view(torch.int64)` / `struct` 比较），不用 `assert_close`，避免容差掩盖。
三条路径都用 `grid=(1,1)`、`BLOCK_SIZE=1`，与真实用例的选中配置一致。

## 4. 结果对应动作（决定树）

| (a) | (b) | (c) | 判定 | 下一步动作 |
| --- | --- | --- | --- | --- |
| 0.0 | 0.0 | 0.0 | H-A 成立 | 收在 `tl.load` 的 f64 读路径：查指针算术类型（`src*stride+cols` 是否被按 f32 步进）、`tl.load` 的 dtype 推断、以及该后端 FP64 读能力。先做指针步进的单变量实验，再谈改动 |
| -0.6832… | 0.0 | 0.0 | H-B 成立 | 收在 `to(tl.float32)`：查降位是否被编译成 `0`（看 PTX/LLIR 中是否有 cvt），是否需要显式 `tl.cast`/中间 f32 变量 |
| -0.6832… | -0.6832… | 0.0 | H-C 成立 | 回到真实 kernel：只读导出 `PACK_RANK`/`BLOCK_SIZE`/`pos`/`dst_mask` 的实际取值，定位改写该槽位的分支 |
| (c) 不为 0.0 | — | — | 探针自身失效 | 停止，先修探针（store 路径或回读有问题），本轮不出结论 |

任一路径出现编译失败或 launch 失败 ⇒ 记为阶段信息（编译 vs 运行时），不当作数值结论。

## 5. 预算与停止条件

- 1 轮、1 个设备进程、3 次极小 kernel 执行；wall clock 上限 15 分钟。
- 只跑 `float64`；不重跑 FP32、不跑全量 optest/benchmark、不装 vLLM、不改依赖、不动 `tests/` 与 `benchmark/`。
- 三条路径结果齐了即停并出判定，**不在同一轮里顺手改算子**。
- 出现编译/launch 失败、或探针自身失效，也停，记录现场。

## 6. 是否需要扩大授权

- 本轮**不需要**：只读诊断 + 临时探针脚本（写在容器临时目录，不落仓库）。
- 修复轮**需要**先决定落点：
  - 优先在 `src/flaggems_vllm/runtime/backend/_iluvatar/` 内做 vendor override —— 在本任务 `paths.allowed` 内，可直接做；
  - 若判定必须改公共 `src/flaggems_vllm/ops/batch_shard.py`（该文件按 vendor 自适应，不在 `_iluvatar` 目录下），**必须先**把该文件加入 `paths.allowed`、写明调用方检查结论（谁还在用这条路径、加 vendor 守卫会不会影响其他后端），再动手。
- 任何情况下都不放宽 `check_case` 的 `rtol/atol`、不跳过 `float64` 用例、不改 vLLM 参考。
