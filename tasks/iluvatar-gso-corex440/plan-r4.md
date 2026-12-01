# round 4 单决策计划：确认「typed FP64 load 返回 0」的性质，并据此定修复落点

> **补记（round 4 静态核对后追加，原始内容不删）**
>
> 本计划与 round 3 记录里有两处把**待验推断**写成了**已定论**，在此更正，原始实验结果与原始表述均保留：
>
> 1. 表中「零值位置：在 `fptrunc` 之前」过强。B 路径（f64 load → trunc → f32 store）得 `0x00000000`，只证明**零值出现在 `fptrunc` 的输出**，即 `v1f64` 读取或 `fptrunc` 二者之一有问题，不能单方面判给读取侧；「`fptrunc` 之前」这个说法把二选一当成了已排除一项。
> 2. 「typed FP64 读取返回 0」这句结论建立在 A 的 `out_a_f64` 输出上，而该缓冲在 round 3 中**没有 launch 前 dump**（探针缺陷 V2：`dump()` 只在三条 `launch()` 之后调用，见 `probe_r21.py` 第 197–200 行）。既缺 launch 前基线，就不能排除「哨兵压根没写进去/整块被清零」这一读法，故 f64 存储侧只被间接支持。
> 3. 因此 `task.next_step` 原先把位型分支写反（写成「读出 `0xbfe5dcf6e0…` ⇒ load 本身错」）已一并改正：读出正确位型恰恰证明 load 正确。改正后的表述以 `task.json` 为准。
>
> 以下第 1 节的表格保留原文，请连同本补记一起读。

本文件只服务下一轮。已发生的事实见 round 3 记录与
`evidence/iluvatar-gso-corex440-r21-fp64-typed-read.md`。

## 1. 已确认（不必重测）

| 项 | 结论 | 依据 |
| --- | --- | --- |
| 输出存储 / 掩码 / 回读 | 正常 | C 写 `-0.5` 得 `0xBF000000`，其余 lane 保持哨兵 |
| 地址计算与 8 字节搬运 | 正常 | A 的原始 i64 读写得 `0xbfe5dcf6e0000000` |
| 零值位置 | 在 `fptrunc` 之前 | B 与 C 用同一个 `stp.vs.pred.i32` 掩码存储，B 仍得 `0x00000000` |
| 输入是否 f32 精确 | 是（低 29 位尾数全 0） | 造数走 `randn`(f32) → `.to(f64)` ⇒ 正确实现的 f32 位型必须逐位等于 `0xbf2ee7b7` |

## 2. 待判定的唯一问题

**`llvm.bi.load.kop.v1f64` 读同一地址返回 0 —— 这是 lowering 缺陷，还是该卡/驱动的 FP64 读取能力不成立？**

两者决定了修复形态完全不同：

- lowering 缺陷 ⇒ 可绕：在 `_iluvatar` 内按 `int64` 读、再位重解释成 f64，语义等价且不损失精度；
- 平台能力缺失 ⇒ 绕不过读，只能在该后端禁用/短路 FP64 路径并显式报错（不能静默返回 0）。

## 3. 最小实验（一轮，一个设备进程）

| 步骤 | 做什么 | 为什么需要 |
| --- | --- | --- |
| (a) | `v = tl.load(f64_ptr + offs, mask, other=-inf)` → `tl.store(i64_ptr + offs, v.to(tl.int64, bitcast=True), mask)` | 用**已证明正确的 i64 存储**把 load 的位型原样取出，绕开有争议的 f64 存储 |
| (b) | 在 launch **前** dump 一次 f64 输出缓冲与 i64 输出缓冲 | 补 round 3 的 V2：证明哨兵在设备上真的写进去了 |
| (c) | 同址 f64 load → 立即 f64 store（不经 cast） | 若 (a) 已证 load 正确，用 (c) 单独判定 f64 存储是否可信 |

预算：1 轮、1 个设备进程、3 次极小 kernel、profile 0、探针 180 s、总窗口 15 min。
只跑 fp64；不跑 optest、不装 vLLM、不改依赖、不动 `tests/`/`benchmark/`/`reference`/`conftest`。

## 4. 结果对应动作

| (a) 读出 | (b) | 判定 | 动作 |
| --- | --- | --- | --- |
| `0x0000000000000000` | 哨兵正常 | **load 本身返回 0** | 定级为 typed f64 读取缺陷：修复只能在 `_iluvatar` 内改走 i64 读取 + 位重解释；同时把探针、IR、位型对照整理成上游 issue 材料（不发 PR） |
| `0xbfe5dcf6e0000000` | 哨兵正常 | load 正确 ⇒ round 3 的“load 错”结论**被推翻** | 立即回撤 round 3 判读，把范围移回 `fptrunc`/存储；用 (c) 单独判 f64 存储 |
| 任意 | 哨兵已被清零 | 探针前置条件失效 | 停止，先修探针（f64 的 `torch.full` 可能未生效），本轮不出结论 |
| 编译失败 / launch 失败 | — | 阶段信息 | 记为“编译或 launch 阶段失败”，不当数值结论 |

## 5. 授权边界

- 本轮仍只写源码树外脚本，**不需要**扩授权。
- 修复轮需要先决定落点：`_iluvatar` 内 vendor override 在 `paths.allowed` 内可直接做；
  若必须改公共 `src/flaggems_vllm/ops/batch_shard.py`，先入库 `paths.allowed` 并写调用方检查结论。
- 任何情况下不放宽 `check_case` 的 `rtol/atol`、不跳过 fp64 用例、不改 vLLM 参考、不改依赖。
- 正式验收仍只用 `/flagos/bin/flagos-optest`；本计划的探针**不是**验收入口。
