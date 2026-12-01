# round 28 — C3 接入审计（BI-V150 / corex 4.4.0 仓库静态核对）：既有后端分派机制无法让官方 optest 命中 C3，阻塞交付

- 日期：2026-12-01（round 28）
- 候选：C3（源码 sha256 `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`，r6 工作树未提交改动，**本轮零改动**）
- 一句话结论：**在「只能修改 `src/flaggems_vllm/runtime/backend/_iluvatar/`、公共 hook 已被否决」的约束下，仓库既有后端注册/分派机制不能让官方 optest 实际执行 C3——官方测试两个阶段与生产调用链读取的都是 `flaggems_vllm.ops.batch_shard` 模块属性，而既有扩展点（`SpecOpRegistrar`）只能写顶层包命名空间的公开算子名。按任务书四交付阻塞结论：不启动设备测试、不修改任何源码、不重复申请公共文件修改。**

---

## 1. 任务与口径

唯一目标：确认仓库已有的后端注册/分派机制能否让官方 optest（`7be01746703f93517b18cd123a73263aa6b8a994`）实际执行 Iluvatar 的 C3。可以 → 只在后端目录内注册并单次运行 optest；不可以 → 交付调用链与扩展点缺失证据并停止。本轮不增加数值候选、不重做诊断实验、不应用 `r27-public-hook.patch`。

## 2. 开工检查（起点固定，零未知改动）

| 项 | 值 |
|---|---|
| HEAD | `12e1599634bc7552f5a82be3cc3e77e1c5ceded1`（C1 提交，C3 是未提交改动，未混淆） |
| `git status --porcelain` | 恰 1 行 `M src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py` |
| `git diff --stat` | 1 file changed, 466 insertions(+), 297 deletions(-)（= C3 本身） |
| C3 sha256 | `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`（开工/结束两处一致） |
| 公共文件 | 零未知改动 |
| 既有有效证据 | round26 已执行 75 条 + round27 补跑 22 条（rc=0）——诊断记录，未重跑 |

## 3. 既有后端注册/分派机制（实际代码依据）

**加载链**（`flaggems_vllm/__init__.py` 尾部）：

```python
from flaggems_vllm import runtime            # 先加载 runtime 包
from flaggems_vllm.ops import *              # 执行 ops 包（batch_shard 在此加载并定义全部 kernel）
runtime.replace_customized_ops(globals())    # registry = 顶层包命名空间
```

**注册器**（`runtime/backend/__init__.py`，`runtime/__init__.py:75-77` 调用）：

```python
class SpecOpRegistrar:
    def apply(self, vendor=None):
        for event in self._get_specific_events():        # (_state, BackendArchEvent(), TritonVersionEvent())
            if not event.is_available():
                continue
            operators = event.get_ops(vendor)            # [(fn_name, fn), ...]
            for fn_name, fn in operators:
                self._globals[fn_name] = fn              # ← 唯一写法：registry[公开函数名] = 后端函数
```

**函数来源**（`get_customized_ops` → `import_vendor_extra_lib`）：导入 `flaggems_vllm.runtime.backend._iluvatar.ops` 与 `.fused` 两个**包**，`inspect.getmembers(module, inspect.isfunction)` 只取包 `__init__.py` 顶层函数。`BackendArchEvent`（arch 子目录）与 `TritonVersionEvent`（`triton_<ver>` 子目录）是同一 registry 的分层来源，写法相同。

**扩展点形态**（`_iluvatar/ops/__init__.py` 实测）：re-export 12 个**公开算子函数**（`fused_add_rms_norm`、`cooperative_topk`、`gemma_rms_norm`、`scaled_int8_quant` 等）——全部先例都是公开算子级替换，**没有任何模块属性级或私有 kernel 级的替换通道**。

⇒ **机制粒度 = 顶层包命名空间（`flaggems_vllm.<op_name>`）的公开算子名替换。**

## 4. 官方 optest 实际使用的路径（两阶段实测代码依据）

optest 7be0174（与 r18 实录同一版本，行为 = 调度 pytest 子进程跑 `tests/` 与 `benchmark/`）。两阶段测试文件**取实现的方式完全相同**：

| 位置 | 代码 | 含义 |
|---|---|---|
| `benchmark/test_batch_shard.py:16` | `from flaggems_vllm.ops import batch_shard as impl` | impl = **公共模块对象** |
| `tests/test_batch_shard.py:23` | `from flaggems_vllm.ops import batch_shard as impl` | 同上（accuracy 阶段） |
| `tests/test_batch_shard.py:8-14` | `from benchmark.test_batch_shard import (KERNEL_NAMES, REFERENCE_KERNELS, check_case, make_case, run_candidate, run_reference)` | accuracy 复用 benchmark 的执行函数 |
| `benchmark/test_batch_shard.py:309` | `kernel = getattr(impl, case.name)` | **全部 kernel 级用例从这里取候选**（含 `test_gather_sampler_output_perf[_pack_logprobs_kernel]`——r18 基线唯一 benchmark 失败用例） |
| `benchmark/test_batch_shard.py:316` | `layout = impl._HAS_LAYOUT ...` | 布局开关也读模块属性 |
| `tests/test_batch_shard.py:342` | `result = impl.gather_sampler_output(...)` | 唯一公开算子级用例同样读模块属性 |

`tests/test_batch_shard.py` 对 `flaggems_vllm` 的全部 import 只有上述三行（`device`/`runtime`/`impl`），**没有任何用例读顶层包的算子名**。r18 实录的 accuracy 119 例（`test_pack_unpack[name-…]` × KERNEL_NAMES 等）与 benchmark 用例全部经 `run_candidate` → `getattr(impl, case.name)` 执行。

## 5. 生产调用链（同源）

`ops/batch_shard.py`：`gather_sampler_output`(:521) → `_gather_logprobs_tensors`(:426) → `_pack_logprobs_kernel[grid](...)`(:453，**模块全局名**，读 `batch_shard.__globals__`)。注册机制对这条链同样不可见——即使顶层包 `flaggems_vllm.gather_sampler_output` 被替换为后端版，vLLM 生产侧经 `from flaggems_vllm.ops import …` 或模块属性取得的仍是公共实现。

## 6. 合规路径穷举与排除（全部在 `_iluvatar/` 目录内尝试的形态）

| # | 方案 | 结果 |
|---|---|---|
| a | `_iluvatar/ops/` 定义后端版 `gather_sampler_output` | 注册后写 `flaggems_vllm.gather_sampler_output`（顶层包名）；官方测试读 `flaggems_vllm.ops.batch_shard.gather_sampler_output`（tests:342 经 `impl.`）——**同名不同命名空间，不命中** |
| b | `_iluvatar/ops/` 定义 `_pack_logprobs_kernel` | 只给顶层包**新增**一个本就不导出的名字；`batch_shard._pack_logprobs_kernel` 不变——不命中 |
| c | 在 `_iluvatar/` 内 import batch_shard 后改模块属性 | = monkeypatch 公共模块，任务书明令禁止 |
| d | 影子模块 / 替换 `sys.modules` / 改导入器 | = 暗中替换公共模块，任务书明令禁止 |
| e | `op_black_list.yaml` / `tune_configs.yaml` / heuristics | 只能跳过用例或调参，不能让 C3 被执行；过滤用例属禁止项 |

任务书四的预警精确命中：「仅证明包顶层函数已替换不够；若官方测试仍读取公共 batch_shard 模块里的旧 kernel，不得认为 C3 已接入」——实测官方测试**连顶层包都不读**。

## 7. 阻塞结论（任务书四要求的四要素）

1. **哪个调用点绕过现有后端分派**：① 官方两阶段 `run_candidate` 的 `kernel = getattr(impl, case.name)`（`benchmark/test_batch_shard.py:309`，`impl` 来自 `benchmark:16` 与 `tests:23` 的 `from flaggems_vllm.ops import batch_shard as impl`）；② 生产链 `_gather_logprobs_tensors` 内 `_pack_logprobs_kernel[grid]`（`ops/batch_shard.py:453`，模块全局名）。
2. **现有扩展点具体缺什么**：`SpecOpRegistrar` 的 registry 是顶层包 globals，只支持「公开算子函数名」的替换；**没有模块属性级或私有 kernel 级的替换通道**；`_pack_logprobs_kernel` / `_gather_logprobs_tensors` 不是顶层包导出名，`gather_sampler_output` 虽是导出名但官方测试不经顶层包读取。
3. **为何后端内方案无法解决**：要让官方 optest 命中 C3，必须改变 `flaggems_vllm.ops.batch_shard` 模块内部的名字绑定——那要么修改公共文件（`ops/batch_shard.py`，公共 hook 已被否决、任务书禁止），要么在导入期对公共模块做属性赋值/monkeypatch/模块替换（任务书明令禁止）。`_iluvatar/` 目录内的任何注册写入都无法到达 `batch_shard.__globals__`。
4. **哪些源码与候选保持原样**：全部。r6 HEAD `12e1599…` + C3 未提交改动（sha `197da11f…`）开工/结束复核一致；公共文件零改动；`r27-public-hook.patch` 未应用；C1/C2/C3 与全部旧证据保留；本轮零设备执行（`fuser /dev/iluvatar6` 全程无占用）、未建容器、未运行 optest。

## 8. 台账与归档

- 台账：`R-iluvatar-gso-corex440-009.json`（outcome=**blocked**；correctness=not_run——未运行官方 optest，不能用无效测试制造「官方通过」；performance=not_evaluated；scope=within——本轮零源码改动）。
- 证据：`evidence_2026-11-27/round28/dispatch_audit_evidence.txt`（sha `72004a01…`，静态核对全部代码依据的汇编）。
- baseline/speedup 继续 null；未验证的后端明确未验证；台账单测不算算子验证。

## 9. 下一步（需用户决策，本轮不自行推进）

C3 要过官方验收只有一条已知路径：公共侧单点绑定（`r27-public-hook.patch`，`ops/batch_shard.py` 末尾 6 行工厂 + `vendor_name` 门控）——该方案已有完整审阅文档与可 apply 补丁，但公共文件修改已被否决。若否决维持，C3 停留在「诊断覆盖补齐、未官方验收」状态；若未来解禁，按 round27 补丁文档 §4 的 5 步执行（应用 → optest 两阶段 → 端到端命中 → 其他后端 → 性能口径）。
