# round 24 — 公共接入草案：只在 `batch_shard` 模块精确绑定这一个 Iluvatar kernel

> **状态：草案，未应用、未推送、未开 PR。** `git status` 只有候选文件那一行。
> 本轮的候选 C2 已判 `reject`（有限值边界不成立，见
> `iluvatar-gso-corex440-r24-fp64-c2-boundary.md`），因此**本草案随候选一同挂起**：
> 它描述的是「某个 Iluvatar 私有 kernel 将来被接受时，公共侧最小需要的那一处改动」，
> 不是为 C2 现在就要落地的东西。**不得**把本文当作 C2 已通过验收的证据。

---

## 1. 要解决的问题（一句话）

`_pack_logprobs_kernel` 在 Iluvatar 上需要一份后端私有实现，但公共侧**只有一个调用点**，
且它按**模块全局名**调用：

```python
# src/flaggems_vllm/ops/batch_shard.py:453（基线 117c053）
_pack_logprobs_kernel[
    lambda meta: (triton.cdiv(num_reqs, meta["BLOCK_ROWS"]), k)
](...)
```

所以最小改动就是**在 `batch_shard` 这个模块里、在它自己执行完之前，把这个全局名换掉**。
不需要注册框架，不需要改 `ops/__init__.py`，不需要改 `runtime/`。

## 2. 完整导入关系（为什么这样不会成环）

```
flaggems_vllm/__init__.py
├── from flaggems_vllm import runtime          # 先加载 runtime 包
├── from flaggems_vllm.ops import *            # ← 这一步执行 ops/batch_shard.py
│       └── ops/batch_shard.py
│             ├── from flaggems_vllm import runtime        （已就绪）
│             ├── from flaggems_vllm.utils import ...       （utils 不 import ops）
│             └── 【新增】from ..runtime.backend._iluvatar.private_kernels import …
│                     └── private_kernels.py
│                           ├── import torch / triton / triton.language
│                           ├── from flaggems_vllm import runtime
│                           └── from flaggems_vllm.utils import has_triton_tle_attrs, libentry, libtuner
└── runtime.replace_customized_ops(globals())  # registry 是**顶层包命名空间**
```

三条检查：

1. `private_kernels.py` **不 import `flaggems_vllm.ops.*`**，也不 import `batch_shard`，
   所以从 `batch_shard` 里反向 import 它不构成环。
2. `private_kernels.py` 在**模块导入期**会执行 `runtime.get_tuned_config("pack_logprobs")`
   （`@libtuner(configs=…)` 的实参）——`runtime` 此时已完全就绪（它是 `__init__.py` 的第一批
   import），实测可行（C2 在设备上导入成功，`arg_names` 19 项齐全）。
3. `replace_customized_ops(globals())` 的 registry 是**顶层包**的命名空间
   （`SpecOpRegistrar(registry=_globals, vendor=device.vendor_name).apply()`），
   它**改不到** `batch_shard` 模块里的全局名。这就是为什么必须换在 `batch_shard` 自己身上，
   而不是在顶层包上加一行。

## 3. 具体 hunk（一个文件、6 行）

`src/flaggems_vllm/ops/batch_shard.py`，追加在文件**末尾**（`_gather_logprobs_tensors`
定义之后，模块作用域）：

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

要点：

* **门控用 `runtime.device.vendor_name`**，与公共代码里 `_HAS_LAYOUT` 的判定同一来源
  （实测值：`vendor_name='iluvatar'`、`device.name='cuda'`）。
* 用**工厂**而不是直接赋值 `= pack_logprobs_kernel_override`，是因为后端实现必须拿到
  「原来的那个 kernel 对象」才能做非 FP64 委托；工厂的入参就是这个对象。
* 名字保持在**同一模块作用域**，所以 `_gather_logprobs_tensors.__globals__` 里的调用点
  自动拿到新对象，调用点代码**一行不改**。
* 放在模块末尾而不是顶部，是为了 `_pack_logprobs_kernel` 此时已定义、`runtime` 已就绪，
  且 `import` 语句只在需要时执行（非 Iluvatar 后端根本不 import 后端私有模块）。

## 4. 调用方与受影响面

`_pack_logprobs_kernel` 在基线仓库里的全部引用（`grep -rn`，排除候选文件自身）：

| 位置 | 用法 | 本 hunk 的影响 |
| --- | --- | --- |
| `src/flaggems_vllm/ops/batch_shard.py:453` | `_pack_logprobs_kernel[grid](…)`，**模块全局名** | 直接命中，无需改动 |
| `benchmark/test_batch_shard.py:29` | `from flaggems_vllm.ops.batch_shard import …, _pack_logprobs_kernel, …` | 模块执行完后取属性 ⇒ 拿到新对象 |
| `benchmark/test_batch_shard.py:44` | 放进 `REFERENCE_KERNELS` 字典，但取的是 **vLLM 的**同名 kernel | 不受影响 |
| `benchmark/test_batch_shard.py:214` | `make_case` 内按名字造 case | 不受影响 |
| `benchmark/test_batch_shard.py:323` | `kernel[grid](…)`，`kernel = getattr(impl, case.name)` | 运行期取属性 ⇒ 拿到新对象 |
| `benchmark/test_batch_shard.py:458` | 形状表里的名字字符串 | 不受影响 |

`batch_shard.py` 内的其他四个 kernel（`_pack_sampler_output_kernel`、
`_unpack_gathered_output_kernel`、`_unpack_logprobs_kernel`、以及
`_gather_logprobs_tensors` 本身）**完全不动**。

## 5. 受影响后端

| 后端 | 影响 | 验证状态 |
| --- | --- | --- |
| iluvatar（BI-V150 / COREX 4.4.0） | 走 override | 只到树外回归，**未过官方验收** |
| nvidia | `vendor_name != "iluvatar"` ⇒ 原样返回原 kernel，**代码路径不变** | **未实测**（无设备） |
| amd / metax / mthreads / cambricon / kunlunxin / hygon / biren / enflame / spacemit / sunrise / thead / tsingmicro | 同上，原样返回 | **未实测**（无设备） |

「原样返回」是**代码层面**的保证（同一条 `return default`），不等于「已验证无回归」。
其他后端必须各自补跑一遍 `flagos-optest` 才能说无影响；在没有设备的情况下**一律写未验证**。

## 6. 为什么不用通用注册框架

1. **只有一个调用点、一个 kernel。** 通用注册（`PRIVATE_KERNELS` 表 + `apply_private_kernels`
   + 后端 `__init__` 惰性再导出）在 round 23 的草案里要动 3 个公共文件、加一层间接，
   收益是「以后再加 kernel 方便」——而现在没有第二个 kernel。
2. **注册表在 `runtime/` 层解决不了这个案例。** 名字被 `_gather_logprobs_tensors` 以
   **模块全局名**引用，注册表改的是顶层包命名空间，改不到 `batch_shard` 的 `__globals__`；
   要生效仍然得在 `batch_shard` 里加一行回写——那就已经有单点绑定了，注册表是多余的。
3. **导入副作用越小越好。** 单点绑定只在 `vendor_name == "iluvatar"` 时 import 后端私有模块；
   通用注册会在所有后端的 `__init__.py` 路径上多一次查表与一次可能的 import。

## 7. 回归计划（获准并实施后，5 步）

1. **树外回归先全绿**：`round24/regress_c2.py` 的 51 项必须全 `OK`，含 strided 覆盖成立、
   `specials/全临界位型` br1/br2/br4 三种 `BLOCK_ROWS`、`benchmark/f64/{min,pad,truncate,strided}`。
   现有状态是 `OK=32 FAIL=19`，**不具备实施条件**。
2. **官方两阶段**：`/flagos/bin/flagos-optest`（正式验收入口，两阶段各一次）：
   accuracy 阶段 `failed=0 且 errors=0 且子进程退出码 0`；benchmark 阶段内置
   `check_case`（`rtol=0, atol=0, equal_nan=True`）对每个被选中的 dtype 全过。
3. **命中证据升到端到端**：在真实 `gather_sampler_output` 调用里确认走的是 override
   （现在只有绑定级的链 A / 链 B）。
4. **其他后端**：各自 `flagos-optest` 一轮，确认 `_pack_logprobs_kernel` 仍是原对象
   （建议加一条断言：非 iluvatar 下 `_pack_logprobs_kernel.__module__` 不含 `_iluvatar`）。
5. **性能**：`baseline/speedup` 仍是 `null`（无同卡 vLLM 参考）；本 hunk 不改计时口径。

## 8. 回退方法

* **一行回退**：删掉 §3 那 6 行（`_bind_pack_logprobs_kernel` 定义 + 一次赋值）即可，
  没有第二个改动点，也没有需要清理的注册状态。
* **不改代码的临时回退**（若要保留 hunk 但关掉）：把门控改成环境变量开关
  （`os.environ.get("FG_ILUVATAR_PACK_LOGPROBS", "1") != "0"`），默认开、出问题置 0。
  这一条**未实现**，只是备选方案。
* 后端私有文件本身独立成文件，删除该文件即回到「只有公共实现」的状态。

## 9. 明确不做的三件事

1. 不应用本草案（`git status` 只有候选文件那一行；`apply_private_kernels` 之类的框架未引入）。
2. 不推送、不开 PR。
3. **不接受**任何「16/19」「失败不扩大」「只有 f64 退化用例失败」作为验收标准——
   正式标准只有第 7 节第 2 条。
