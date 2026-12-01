# 公共接入申请（round 23）——`_pack_logprobs_kernel` 私有 kernel 的精确绑定

**状态：申请中，未实施。** 主工作树、117c053 基线树的 `git status` 均为 0 行；本文件
只描述**待批准的 diff**，没有一行公共代码被改过，也没有用后端导入副作用去绕。
GitHub 上传 / 推送 / PR 继续暂停。

---

## 1. 请求批准的两处公共改动

### hunk 1 —— `src/flaggems_vllm/runtime/backend/__init__.py`（文件末尾，`__all__` 之前）

```python
def get_private_kernels(vendor_name=None):
    """当前已加载厂商模块提供的、按 (模块全名, kernel 名) 精确绑定的私有 kernel 表。

    厂商模块可以提供一个 ``PRIVATE_KERNELS`` 映射；没有就返回空表。查询不触发
    厂商模块导入以外的任何副作用，也不改写任何公共对象。
    """
    module = _state.vendor_module
    if module is None:
        module = get_vendor_module(vendor_name)
    return getattr(module, "PRIVATE_KERNELS", {})


def apply_private_kernels(module_name, namespace, vendor_name=None):
    """把厂商私有 kernel 精确替换进目标模块的命名空间，返回实际生效的名字。

    只有 ``(module_name, kernel_name)`` 与目标模块**完全相等**且该名字已存在于
    ``namespace`` 时才替换；不做前缀匹配、不做批量覆盖、不碰其他模块。
    """
    applied = []
    for (target, kernel), factory in get_private_kernels(vendor_name).items():
        if target == module_name and kernel in namespace:
            namespace[kernel] = factory(namespace[kernel])
            applied.append(kernel)
    return applied
```

### hunk 2 —— `src/flaggems_vllm/ops/batch_shard.py`（文件末尾，模块级）

```python
# 厂商私有实现只在 (模块全名, kernel 名) 精确匹配时替换这一个 kernel。
_PRIVATE_KERNELS_APPLIED = runtime.apply_private_kernels(__name__, globals())
```

### hunk 3 —— 候选包内的补一行（**在后端目录内，不需授权**，随 hunk 1/2 一起落地）

`src/flaggems_vllm/runtime/backend/_iluvatar/__init__.py`：

```python
def get_private_kernels():
    """延迟导入，避免后端包导入期就把私有 kernel 模块拉起来。"""
    from .private_kernels import PRIVATE_KERNELS

    return PRIVATE_KERNELS


PRIVATE_KERNELS = ...  # 见下：用惰性属性或上方函数二选一
```

更稳的写法是让 hunk 1 优先调用 `get_private_kernels()` 这个**函数**，回退到
`PRIVATE_KERNELS` 表，这样 `_iluvatar` 包的导入期不会额外拉起 triton 调优表。
pytest 里断言 `_PRIVATE_KERNELS_APPLIED == ["_pack_logprobs_kernel"]` 即可作为
「只绑了一个」的守门。

> hunk 3 尚未写入候选分支：本轮判读为 `blocked`，先不把「随授权才生效」的代码
> 提前落地，避免出现半接线的中间态。

## 2. 为什么「后端局部注册」不够

三条路径各自印证同一件事：加一个 `_iluvatar/ops/batch_shard.py` 里同名的
`gather_sampler_output`，**命不中** optest 的子 kernel 测试。

1. `runtime.replace_customized_ops(globals())` 只往**包顶层**
   `flaggems_vllm` 的命名空间写；`get_customized_ops` 用
   `inspect.getmembers(_state.ops_module, inspect.isfunction)` 枚举，
   一旦某个名字已是函数就不会再被替换，先到先得，导入顺序敏感。
2. 子 kernel 测试取的是**模块属性**：
   `from flaggems_vllm.ops import batch_shard as impl` +
   `getattr(impl, case.name)`（`benchmark/test_batch_shard.py:16/309/331`）。
   这条路径完全绕过包顶层命名空间。
3. 公开入口的内部调用点用的是**本模块的全局名**
   `_pack_logprobs_kernel`（`batch_shard.py:453`），也只有改这个条目才命中。

而 `_pack_logprobs_kernel` 是 `@libentry` + `@libtuner` 装饰过的对象，无法从后端
目录里用「同名函数」覆盖——它既不在 `flaggems_vllm.ops` 包里，也不接受鸭子类型。
**结论：必须有一处公共改动，把「按名字精确替换」这个动作放到公共侧执行。**

## 3. 已识别的调用方（会被 hunk 2 影响到的全部位置）

| 位置 | 用法 | 影响 |
| --- | --- | --- |
| `ops/batch_shard.py:453`（`_gather_logprobs_tensors`） | `_pack_logprobs_kernel[grid](...)` | 链 A：FP64 输入走候选，其他 dtype 委托公共实现 |
| `ops/batch_shard.py:521`（`gather_sampler_output`） | 间接 | 同上 |
| `benchmark/test_batch_shard.py:29/44/70`（`run_candidate`） | `getattr(impl, case.name)` | 链 B：optest 子 kernel 测试 |
| `benchmark/test_batch_shard.py:303`（`run_reference`） | `REFERENCE_KERNELS[...]`（vLLM 自带） | **不受影响**（参照实现来自 vLLM，不查 `impl`） |
| `tests/test_batch_shard.py:23/342` | `impl.gather_sampler_output` | 走链 A |

## 4. 受影响的后端

* `_iluvatar`：唯一提供 `PRIVATE_KERNELS` 的后端，也只有 COREX 4.4.0 / triton
  3.6.0-FlagTree 这一个组合被实测过。
* 其他后端：`get_private_kernels` 返回空表 ⇒ `apply_private_kernels` 返回 `[]`，
  `globals()` 一个条目都不变。**nvidia / amd / spacemit 等后端的执行路径与字节码
  完全相同**，唯一的额外成本是导入期一次 `getattr`。
* 上游 vLLM 参照（`run_reference`）不经过 `impl`，不受影响。

## 5. 回归计划（获授权后，一次设备进程内按序执行）

1. `python -c "import flaggems_vllm.ops.batch_shard as m; print(m._PRIVATE_KERNELS_APPLIED)"`
   → 必须恰好是 `['_pack_logprobs_kernel']`（证明「只绑一个」）。
2. 树外回归 `regress_r23_pack_fp64.py`：要求 16/19 通过，且**失败集合不扩大**
   （当前已知失败：`specials` + 2 项 strided 覆盖洞）。
3. `benchmark.run_candidate + check_case` 的 f64 / f32 两个用例（本轮因
   `pytest.hookimpl` 导入依赖未跑通，需先补 `pytest` 依赖）。
4. 官方 `/flagos/bin/flagos-optest` 对 `gather_sampler_output` 跑一次完整
   accuracy + benchmark：记录两阶段目标计数、全局收集错误、跳过项、独立退出码；
   无同卡参考时 speedup 继续 `null`。
5. 非 iluvatar 后端只做**导入期冒烟**（不占设备）：断言 `apply_private_kernels`
   返回 `[]` 且 `batch_shard` 的 `_pack_logprobs_kernel` 对象 id 不变。

## 6. 回退方法

* 删掉 hunk 2 那一行 → `PRIVATE_KERNELS` 再没人调用，行为立刻回到 117c053，
  后端文件保留也不影响任何路径（它就是一张没人读的表）。
* 若要连 hunk 1 一起撤：`apply_private_kernels` / `get_private_kernels` 无其他
  调用方，删除即回到原状。
* 三者都不改 `_pack_logprobs_kernel` 的签名、调优表 key、`configs` 或任何 kernel
  体，因此**不存在需要回滚的数值行为**。

## 7. 明确不做的事

* 不用 `replace_customized_ops(globals())` 做命中手段（它只覆盖包顶层，且会被
  「先到先得」吞掉，不能作为命中证明）。
* 不在 `_iluvatar/__init__.py` 里偷偷改写 `flaggems_vllm.ops.*`（那就是绕过授权）。
* 不做前缀/通配匹配，`PRIVATE_KERNELS` 只允许 `(模块全名, kernel 名)` 精确键。
