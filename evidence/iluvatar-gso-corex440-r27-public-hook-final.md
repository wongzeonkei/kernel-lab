# round 27 — 公共接入最终补丁（供审阅）：`batch_shard` 单点绑定 Iluvatar `_pack_logprobs_kernel`

> **状态：最终版，供审阅。未应用、未推送、未开 PR。**
> 依据 round 24 草案（`iluvatar-gso-corex440-r24-public-hook-proposal.md`）升级：草案第 7 节「回归计划」的前置条件第 1 条（树外回归全绿）**现已满足**——round 26 已执行覆盖 75/75 + round 27 补跑 22/22（含 specials/src_short(c8,w0)、strided v2、benchmark 真实 make_case/run_candidate/check_case 路径、packrank、空输入、512×4×1025、f16/bf16/f32 委托逐位）。其余条件（官方两阶段 optest、端到端命中证据、其他后端回归、性能口径）**均未完成**，故本补丁仍不应用。
> 配套可 apply 的补丁文件：`iluvatar-gso-corex440-r27-public-hook.patch`（基于基线 `117c053` 的 `batch_shard.py`，613 行、sha256 `7b809c7def2d9cd271ddde049db3aebf7104bebe19f805e5957785709e6da06f` 构造）。

---

## 1. 前置状态对照（round 24 草案 §7 → 现在）

| 草案条件 | round 27 状态 |
| --- | --- |
| 1. 树外回归全绿（51 项含 strided/specials br1-br4/benchmark f64 四路径） | ✅ **满足**（合并口径 97 项设备结果检查全过：round 26 75/75 + round 27 22/22；60 临界位型逐位型全过；调优与委托契约未破；空载荷 w0 补齐） |
| 2. 官方两阶段 `/flagos/bin/flagos-optest` | ❌ 未运行（公共接入未获授权） |
| 3. 端到端命中证据（真实 `gather_sampler_output` 走 override） | ❌ 未做（现有为绑定级链 A/链 B + 树外回归） |
| 4. 其他后端各自 optest 确认原对象 | ❌ 未做（无设备；非 iluvatar 后端「原样返回」仅为代码层保证） |
| 5. 性能 baseline/speedup | null（无同卡 vLLM 参考实现；不改计时口径） |

## 2. 补丁内容（一个文件、一处追加，核心 6 行 + 注释空行）

`src/flaggems_vllm/ops/batch_shard.py` 末尾（第 613 行 `)` 之后）追加：

```python

# --- Iluvatar FP64 载荷：只为这一个 kernel 做精确绑定（单点，无注册框架） -------------
def _bind_pack_logprobs_kernel(default):
    """非 Iluvatar 原样返回；Iluvatar 换成本后端实现。"""
    if runtime.device.vendor_name != "iluvatar":
        return default
    from flaggems_vllm.runtime.backend._iluvatar.private_kernels import (
        pack_logprobs_kernel_override,
    )

    return pack_logprobs_kernel_override(default)


_pack_logprobs_kernel = _bind_pack_logprobs_kernel(_pack_logprobs_kernel)
```

设计要点（与 round 24 草案一致，逐条仍成立）：

- **门控** `runtime.device.vendor_name != "iluvatar"`（实测 `vendor_name='iluvatar'`、`device.name='cuda'`），非 Iluvatar 后端不 import 后端私有模块，代码路径不变。
- **工厂而非直接赋值**：后端实现需要「原来的 kernel 对象」做非 FP64 委托（round 26/27 已验证委托路径逐位一致且不改参数）。
- **同模块作用域换名**：`_gather_logprobs_tensors.__globals__`（`batch_shard.py:453` 的调用点）与 `benchmark/test_batch_shard.py` 的属性访问自动拿到新对象，调用点零改动。
- **不构成环**：`private_kernels.py` 不 import `flaggems_vllm.ops.*`；`runtime` 在 `__init__.py` 首批加载，模块导入期执行 `runtime.get_tuned_config("pack_logprobs")` 已在设备实测可行（tuned_configs 9 条）。
- **回退**：删除本段即回到原状态，无第二改动点、无注册状态需要清理。

## 3. 候选侧现状（本补丁所绑定对象）

- C3 源码 sha256 `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`（466 行新增 / 20,223 B），以未提交改动存在于独立工作树 `FG-vllm-cand-r6`（HEAD = C1 提交 `12e1599…`）。
- 诊断证据：round 26（75/75）+ round 27（22/22）+ round 24/25 离线验证；triton 编译产物 22 目录 176 文件归档于 `evidence_2026-11-27/round27/triton_cache/`。
- 委托契约：f16/bf16/f32 与公共实现逐位一致（设备实测）；非 FP64 载荷 `hit=None` 委托不改参数（A4c/A4g）。

## 4. 应用前提与后续步骤（获准后）

1. 在基线树应用本 patch（`git apply iluvatar-gso-corex440-r27-public-hook.patch`）+ 装入 C3 后端文件，跑树外回归一次确认绑定端到端生效。
2. `/flagos/bin/flagos-optest` 两阶段：accuracy 阶段 `failed=0 且 errors=0 且子进程退出码 0`；benchmark 阶段内置 `check_case`（`rtol=0, atol=0, equal_nan=True`）对每个被选中的 dtype 全过。
3. 端到端命中证据：真实 `gather_sampler_output` 调用确认走 override。
4. 其他后端各自 optest 一轮（建议断言非 iluvatar 下 `_pack_logprobs_kernel.__module__` 不含 `_iluvatar`）。
5. 性能口径不变（baseline/speedup null，直到有同卡参考实现）。

## 5. 明确不做的三件事（与 round 24 草案一致）

1. 不应用本补丁（`git status` 只有候选文件那一行）。
2. 不推送、不开 PR。
3. 不接受任何低于第 4 节第 2 条（官方两阶段全过）的标准作为验收口径。
