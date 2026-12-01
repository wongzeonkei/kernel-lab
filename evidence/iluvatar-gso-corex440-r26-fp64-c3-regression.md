# round 26 — C3 设备回归（BI-V150，corex 4.4.0）：已执行覆盖零设备失败，脚本自证缺陷触发首错停止

- 日期：2026-11-30（round 26）
- 候选：C3（round 25 离线验证的完整整数域转换，源码 sha256 `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`）
- 工作树：`<DATA>/repos/FG-vllm-cand-r6`（detached HEAD = C1 提交 `12e1599634bc7552f5a82be3cc3e77e1c5ceded1`；C3 以未提交改动装入，恰好 1 文件；**不把旧 HEAD 称为 C3 提交**）
- 一句话结果：**唯一一次设备回归（单 GPU Python 进程、10.2 s、rc=1）中，已执行的设备结果检查 75/75 全过（含全部 60 个临界位型逐位型、调优契约与委托契约、原始失败值翻正）；唯一 FAIL 是脚本自身造数自证在空载荷（numel=0）场景的边界缺陷（torch 2.7.1 对 numel=0 张量 `data_ptr()` 返回 0），kernel 未执行该用例、非候选缺陷；按首错停止纪律停止，20 项标未执行，未重跑。**本轮不能宣称全过，也不构成候选证伪。

---

## 1. 目标与范围（用户任务书口径）

只回答一个问题：C3 完整整数域转换能否在 BI-V150 上通过有效回归，同时保持布局、调优和非 FP64 委托契约。

- 基线 `117c0534320c8501e9b099447453d8e059204320` 不动；C1 提交、C2 工作树（r5）与全部旧证据保留。
- 只允许后端候选及树外脚本变动；未应用公共 hook，未改公共测试/benchmark/参考/分派/CI/依赖/底层运行栈；未推送、未开 PR。
- 一个候选、一个 GPU Python 进程、不得重跑；首错即停。

## 2. 现场预检（全绿后才建容器）

**SSH 形态**（round 24 实际成功形态，从旧转录逐字恢复，不猜别名）：

```
ssh -p <BASTION_PORT> -o ServerAliveInterval=5 -o ServerAliveCountMax=12 -o ConnectTimeout=15 \
    -o ConnectionAttempts=1 -o StrictHostKeyChecking=no -o IdentitiesOnly=yes \
    -o NumberOfPasswordPrompts=0 -i <LOCAL_HOME>/.ssh/<SSH_KEY> \
    -l "<SSH_LOGIN>" <BASTION_HOST> '<cmd>'
```

| 预检项 | 结果 |
|---|---|
| 宿主 | `biv150-host-a`（与 round 24/25 同一授权宿主） |
| 驱动 / 运行栈 | 驱动 4.4.0；runtime corex4.4.0:2.1.2，Image ID `sha256:eef087a8beae5154096175eaf65c8fc8fee33b8d30ace659af6e0f5831538e55`（精确匹配） |
| torch / Triton | 容器内 python 3.12.13、torch 2.7.1、triton 3.6.0（/opt/flagtree），B0 阶段自报一致 |
| 授权卡 | 只用物理卡 6（`/dev/iluvatar6`，容器内逻辑 0，UUID <GPU_UUID_PREFIX>…）；卡 7 未使用；执行前后 `fuser -v /dev/iluvatar6` 均无占用 |
| r6 工作树 | `git worktree add --detach …/FG-vllm-cand-r6 12e1599…`；C3 装入后 `git status` 恰 1 行（`M src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py`），vs C1 = 466 insertions/297 deletions 单文件，vs 基线 = 466 insertions 纯新增，公共文件零改动 |
| C3 哈希硬核对 | 装机文件 sha256 = `197da11f…`（双向核对，与 round 25 验证份逐字节一致）；脚本 A1 阶段再核对一次 |
| r5（C2） | HEAD 12e1599 + 1 行未提交，原样未动 |

## 3. 回归脚本与五项修正的落实

`regress_c3.py`（树外，`<RUN_DIR_R26>/`，sha256 `12809151504c2969f7539c086209275290c455bed2fc0b98257640b6d9b4e9d5`，本地与远端逐字节一致）：

| # | 任务书修正项 | 落实 |
|---|---|---|
| ① | 输出期望用 out_view 自身 shape/stride/storage_offset 并核对实参输出 stride | `rebuild_expected_probs` 只读 `out_view` 元数据；显式核对 `case.args[3] == out_view.stride(0)`，末维 stride 必须 1，不一致 ValueError（修掉 round 24 的源 stride 误用） |
| ② | strided 与输入不变性用原始 int64 存储、整数地址及回读，不经 FP64 contiguous/数值转换 | `make_f64_payload_v2` 返回四元组（f64 视图 / dev int64 整块 / proof / flat 含哨兵）；自证三步 = `dev.cpu()` 整块回读 + 整数地址 `dev[addrs]` gather + 指针算术元数据；输入不变性 `torch.equal(dev.cpu(), torch.tensor(flat))` |
| ③ | 同步异常保留完整 traceback 立即停止 | `sync()` 不吞异常：traceback 落盘 + 置 ABORT + raise |
| ④ | CPU 模型不调用参考函数 | A3 纯 CPU 段与双参考隔离；CPU 检查类 `cat="cpu"` 单列 |
| ⑤ | 分别统计 CPU 检查、设备结果、输入自证、覆盖和未执行项 | `record(status,name,detail,cat)`，cat ∈ {cpu, selfcheck, dev, coverage, skip}；任何 FAIL 置 ABORT，后续用例记「SKIP 未执行（首错停止纪律）」 |

另设 `R26_A_ONLY=1` 开关：只跑 A 段 CPU 自检（A1 哈希 + A2 双参考 + A3 strided 语义 + A0 绑定 + A4-A7），不触碰设备——落实「新改脚本部分先 CPU 自检，通过后直接提交设备，不重做已有效的离线实验」。

**A 段自检过程（两轮）**：首轮 `A_ONLY_RC=3`，A6 失败（`rebuild==ideal:False`）——根因是 ideal 初始化把 `0xBF600000` 当作 −123.0 的 f32 位型（沿用 round 25 `expected_block_r25.py` 的错误注释；`0xBF600000` 实为 −0.875），而 rebuild 走 `store.fill_(-123)` 写入真值 `0xC2F60000`，未写区域两边不同源。修复为 `struct` 实算 `NEG_SENT = unpack("<I", pack("<f", -123.0))[0]` 后重传重跑：**A 段全过（A_ONLY_RC=0）**，详见 `a_only_final_output.txt`。

**附带勘误（记入 round 25 资料）**：`expected_block_r25.py` 中「`0xBF600000 # -123.0 的 f32 位型」注释错误（−123.0 的 f32 位型实为 `0xC2F60000`）。该文件的布局结论因两边同源仍成立，注释本身需更正——本轮不追改已归档历史文件，在此记录。

## 4. 容器与执行

**容器**（非特权，只映射所选设备与必要控制节点）：

```
docker run -d --name r26_c3 --network host --shm-size 8g \
  --device /dev/iluvatar6 --device /dev/itrctl \
  -e CUDA_VISIBLE_DEVICES=0 -e ILUVATAR_VISIBLE_DEVICES=0 \
  -v <DATA>:/work -w /work \
  <INTERNAL_REGISTRY>/flagos-runtime/flagos-runtime-iluvatar-corex4.4.0:2.1.2 sleep infinity
```

（`--network host` 沿用宿主 docker0 损坏的既有规避；清理时 `docker inspect` 复核：`devices=[{/dev/iluvatar6 rwm},{/dev/itrctl rwm}] net=host priv=false`。）

- pytest 9.2.0 容器内恢复（round 24 已验证方式），B0 阶段自报 `version=9.2.0 file=/flagos/lib/python3.12/site-packages/pytest/__init__.py`（真实模块，非占位）。
- **A 段最终轮**（设备回归前，容器内 CPU）：`R26_A_ONLY=1 … timeout --kill-after=5s 180s env PYTHONPATH=… /flagos/bin/python3 -u regress_c3.py` → 全过，`A_ONLY_RC=0`。
- **唯一一次设备回归**（run.sh，脚本在源码树外）：

```
timeout --kill-after=5s 600s env PYTHONPATH="/opt/flagtree:$FG_REPO/src:$FG_REPO" \
  /flagos/bin/python3 -u "$RUN_DIR/regress_c3.py" 2>&1 | tee "$RUN_DIR/regress_c3.log"
```

  外层：`docker exec r26_c3 bash <RUN_DIR_R26>/run.sh 2>&1 | tail -120`；**退出码 rc=1（首错停止）、wall=13 s；设备 python 进程 1 个（pid=242）、脚本自报耗时 10.2 s；未重跑。**

## 5. 逐项结果

### 5.1 分类汇总（记录总数 113）

| 类别 | OK | FAIL | 说明 |
|---|---|---|---|
| CPU 检查 | 14 | 0 | A1 哈希（197da11f…）、A2 双参考 59 样本、A3 strided 语义、A4a-A4g 适配器、A5 60 位型参考一致性、A6 期望重建、A7 造数干跑 |
| 输入/环境自证 | 2 | 1 | B0 pytest+调优表、B1 绑定命中（链 A/链 B True）；**FAIL = src_short(c8,w0) 造数自证**（见 §6） |
| 设备结果检查 | 75 | 0 | 调优契约 2、n1k1c1 7、bp 60、specials 6 |
| 覆盖统计 | 1 | 0 | 临界位型覆盖 60/60 |
| 未执行 | — | — | SKIP=20（首错停止纪律） |

### 5.2 调优契约（不删改调优配置）

- `调优契约/公共实现 f32`：正常入口可用，best=`BLOCK_ROWS:1, WARPS:1`
- `调优契约/C3 委托 f32`：正常入口可用，best=`BLOCK_ROWS:1, WARPS:1`
- B0 快照：tuned_configs(pack_logprobs) 9 条候选原样；specials 调优入口下 tuner 选中 `BLOCK_ROWS:32, WARPS:1`（本轮该项未执行，见 §7——但 n1k1c1/调优入口已过）

### 5.3 原始 1×1×1 失败值翻正（显式 JIT 入口，round 19/23 的原始失败形状）

| 输入 f64 位型 | ref（期望 f32 位型） | 结果 |
|---|---|---|
| 0xBFE5DCF6E0000000 | 0xBF2EE7B7 | OK（round 23 原始失败值） |
| 0x8000000000000000（−0） | 0x80000000 | OK |
| 0x7FF0000000000000（+Inf） | 0x7F800000 | OK |
| 0xFFF0000000000000（−Inf） | 0xFF800000 | OK |
| 0x7FF8000000000000（NaN） | 0x7FC00000 | OK |
| 全临界位型混合 | — | OK（ids/probs/输入不变全过） |
| 调优入口 [tuner] | best=BLOCK_ROWS:32, WARPS:1 | OK |

### 5.4 全部 60 个临界位型逐位型结果（显式 JIT 入口，全部 OK）

每行含义：输入 f64 位型 → 期望/实际 f32 位型（ref 列即逐位型参考，由 round 24/25 双参考产生）；所有行 ids=OK probs=OK 输入不变=True。

| # | 输入 f64 | ref f32 | | # | 输入 f64 | ref f32 | | # | 输入 f64 | ref f32 |
|---|---|---|---|---|---|---|---|---|---|---|
| 00 | 0x3FF0000000000000 | 0x3F800000 | | 20 | 0x3FEFFFFFF0000000 | 0x3F800000 | | 40 | 0x36A0000000000000 | 0x00000001 |
| 01 | 0xBFF0000000000000 | 0xBF800000 | | 21 | 0x3FEFFFFFEFFFFFFF | 0x3F7FFFFF | | 41 | 0x3690000000000000 | 0x00000000 |
| 02 | 0x3FE0000000000000 | 0x3F000000 | | 22 | 0x3FEFFFFFF0000001 | 0x3F800000 | | 42 | 0x3680000000000000 | 0x00000000 |
| 03 | 0x40A0000000000000 | 0x45000000 | | 23 | 0x4000000010000000 | 0x40000000 | | 43 | 0x3690000000000001 | 0x00000001 |
| 04 | 0x47EFFFFFE0000000 | 0x7F7FFFFF | | 24 | 0x400000000FFFFFFF | 0x40000000 | | 44 | 0x368FFFFFFFFFFFFF | 0x00000000 |
| 05 | 0xC7EFFFFFE0000000 | 0xFF7FFFFF | | 25 | 0x4000000010000001 | 0x40000001 | | 45 | 0x0000000000000001 | 0x00000000 |
| 06 | 0x3810000000000000 | 0x00800000 | | 26 | 0x47EFFFFFD0000000 | 0x7F7FFFFE | | 46 | 0x0000000000000000 | 0x00000000 |
| 07 | 0x36A0000000000000 | 0x00000001 | | 27 | 0x47EFFFFFCFFFFFFF | 0x7F7FFFFE | | 47 | 0x8000000000000000 | 0x80000000 |
| 08 | 0x3FD5555555555555 | 0x3EAAAAAB | | 28 | 0x47EFFFFFD0000001 | 0x7F7FFFFF | | 48 | 0x7FF0000000000000 | 0x7F800000 |
| 09 | 0x3FB999999999999A | 0x3DCCCCCD | | 29 | 0x47EFFFFFFFFFFFE0 | 0x7F800000 | | 49 | 0xFFF0000000000000 | 0xFF800000 |
| 10 | 0x400921FB54442D18 | 0x40490FDB | | 30 | 0x47EFFFFFEFFFFFFF | 0x7F7FFFFF | | 50 | 0x7FF8000000000000 | 0x7FC00000 |
| 11 | 0x4005BF0A8B145769 | 0x402DF854 | | 31 | 0x47EFFFFFF0000000 | 0x7F800000 | | 51 | 0xFFF8000000000000 | 0xFFC00000 |
| 12 | 0x3FC2492492492492 | 0x3E124925 | | 32 | 0x47EFFFFFF0000001 | 0x7F800000 | | 52 | 0x7FF0000000000001 | 0x7FC00000 |
| 13 | 0xBFB999999999999A | 0xBDCCCCCD | | 33 | 0x7E37E43C8800759C | 0x7F800000 | | 53 | 0xFFF0000000000001 | 0xFFC00000 |
| 14 | 0x37A16C262777579C | 0x000116C2 | | 34 | 0xFE37E43C8800759C | 0xFF800000 | | 54 | 0x7FFFFFFFFFFFFFFF | 0x7FFFFFFF |
| 15 | 0x366244CE242C5561 | 0x00000000 | | 35 | 0x3810000000000000 | 0x00800000 | | 55 | 0xFFFFFFFFFFFFFFFF | 0xFFFFFFFF |
| 16 | 0x47EFFFFFE54DAFF8 | 0x7F7FFFFF | | 36 | 0x380FFFFFC0000000 | 0x007FFFFF | | 56 | 0x0000000000000001 | 0x00000000 |
| 17 | 0x3FF0000010000000 | 0x3F800000 | | 37 | 0x380FFFFFE0000000 | 0x00800000 | | 57 | 0x0008000000000000 | 0x00000000 |
| 18 | 0x3FF000000FFFFFFF | 0x3F800000 | | 38 | 0x380FFFFFE0000001 | 0x00800000 | | 58 | 0x000FFFFFFFFFFFFF | 0x00000000 |
| 19 | 0x3FF0000010000001 | 0x3F800001 | | 39 | 0x380FFFFFDFFFFFFF | 0x007FFFFF | | 59 | 0xBFE5DCF6E0000000 | 0xBF2EE7B7 |

关键翻正项（round 24 C2 的失败区）：`2^-149 → 0x00000001`（bp07/40）、`2^-150 tie → 0x00000000`（bp41）、`−0 → 0x80000000`（bp47）、±Inf（bp48/49）、±NaN → 0x7FC00000/0xFFC00000 符号一致（bp50-53）、`0x7FFFFFFFFFFFFFFF → 0x7FFFFFFF`（bp54）、r19 原始失败值 `0xBFE5DCF6E0000000 → 0xBF2EE7B7`（bp59）、上溢阈值区 bp[29-32] → 0x7F800000。零符号与其他位型诊断分别记录于每行 ref 列（未增加 NaN payload 要求：NaN 只比「是 NaN + 符号一致」）。

### 5.5 specials（单行/多行分支）

| 用例 | br | 结果 |
|---|---|---|
| n4k3c8/ragged | 1 | OK（stride0=8） |
| n4k3c8/ragged | 2 | OK |
| 全临界位型 | 1 | OK |
| 全临界位型 | 2 | OK |
| 全临界位型 | 4 | OK |
| src_short(c8,w3) | 1 | OK（stride0=3） |
| **src_short(c8,w0)** | 1 | **FAIL（造数自证，见 §6）** |

### 5.6 未执行 20 项（首错停止纪律，按序保留原样）

specials/调优入口；packrank/c6(true)、c6/ragged/br2、c8(false)、c21(true)、c64(false)/br4、c1；empty/n0、empty/total0；strided/f64(v2)、strided/f64/ragged/br2；ext/512x4x1025；dtype/f32、f16、bf16；benchmark/f64/min、f64/strided、f64/pad、f64/truncate、f32/min（真实 make_case/run_candidate/check_case 路径）。

## 6. 首错：输入 / 期望 / 实际

**用例**：`specials/src_short(c8,w0) / 造数自证(v2)` — `storage=True gather=True meta=False elem=8`

| 件 | 值 |
|---|---|
| 输入（位型/形状） | c=8、src_width=w0=0 → counts=[3,2,1,0]，载荷 shape (6, 0)，numel=0；dev = 17 元素 int64 存储（哨兵 17 个）；f64 视图 = `dev.view(torch.float64).as_strided((6,0),(0,1),0)` |
| 期望（脚本自证） | storage 回读 True、gather True、meta 全 True（含 `f64.data_ptr() == dev.data_ptr() + off*8`） |
| 实际 | storage=True、gather=True、**meta=False**（`f64.data_ptr()=0` 而 `dev.data_ptr()=181543104`）；elem=8 正确 |
| kernel 是否执行 | **未执行**（FAIL 发生在造数自证阶段，先于 kernel 调用） |

**根因（diag_w0.py，容器内 CPU 进程，`CUDA_VISIBLE_DEVICES=` 隔离）**：torch 2.7.1 对 numel=0 张量 `data_ptr()` 返回 **0**：

```
numel=0 case:
f64.data_ptr()   = 0
dev.data_ptr()   = 181543104
f64.stride()     = (0, 1)
storage_offset  = 0
untyped_storage = 181543104 181543104
meta data_ptr eq = False
```

即 v2 meta 检查的指针算术等式在空载荷场景必然失败——**脚本自证对空载荷的边界缺陷，非候选缺陷**。诊断脚本第二段（numel>0 对照）因 as_strided (6,3) 需 144 B > 136 B 存储抛 RuntimeError（diag 脚本自身小 bug，关键发现已在出错前打印）。

**定性**：该 FAIL 不构成候选证伪（kernel 未跑）；修复方式是 CPU 侧脚本修正（meta 检查对 numel=0 跳过指针算术或改用 untyped_storage 指针比对），按用户停止纪律**本轮不修不重跑**，留给下一轮申请。

## 7. 本轮定性与边界

1. **已执行覆盖内零设备失败**：75/75 设备结果检查全过，含全部 60 临界位型逐位型、调优契约（公共实现与 C3 委托）、非 FP64 委托契约的前置项、原始失败值全部翻正、输入不变性全过。
2. **本轮回归未完成完整覆盖**：1 项脚本自证缺陷（空载荷 numel=0 的 data_ptr 行为）触发首错停止，20 项未执行（含 strided v2 实际候选结果、benchmark 真实路径、packrank、空输入、512×4×1025、dtype 委托逐位）。
3. 按用户口径：**不能宣称「全过」**；成立的表述是「C3 在本轮已执行覆盖内通过候选诊断回归（设备结果检查 75/75）」。修复自证缺陷属 CPU 侧脚本修正，需下一轮申请再跑，本轮未重跑。
4. 正式验收仍由公共接入获准后的 `/flagos/bin/flagos-optest` 完成；baseline/speedup 继续为 null（本轮无计时）。
5. 编译产物未保存：无编译失败，首错为脚本自证缺陷（非 kernel 编译/执行问题），容器按清理要求删除；如需 JIT 编译产物留档，属下一轮范畴。

## 8. 保留与清理

- **r6 工作树**：C3 未提交改动原样保留（HEAD 12e1599 = C1 提交；1 文件 M；文件 sha256 = `197da11f…` 复核一致；未提交、未推送、无 PR）。公共文件零改动。
- **r5（C2）/基线树/主仓**：原样未动。
- **容器 r26_c3**：已删除（`docker rm -f`；`docker ps -a --filter name=r26_c3` 计数 0）。
- **设备与进程**：清理前后 `fuser -v /dev/iluvatar6` 均无占用；宿主 `ps` 无 regress_c3/run_r26 相关进程；容器内 python 进程在回归结束后即为 0（清理前核实 NO_PYTHON_PROC）。
- **远端日志**：`<DATA>/tmp/run_r26/regress_c3.log`（tee 正本）已取回本地归档；远端目录按既有惯例保留（不含容器）。

## 9. 产物清单与哈希

| 文件（本地 evidence_2026-11-27/round26/） | sha256 | 说明 |
|---|---|---|
| regress_c3.log | 431da24ce2229286c5c50ed22d02406fba604dda024f75b02b05dc6bffc72946 | 设备回归 tee 正本（28,398 B），与远端逐字节一致 |
| regress_c3.py | 12809151504c2969f7539c086209275290c455bed2fc0b98257640b6d9b4e9d5 | 回归脚本（51,220 B），本地/远端/装机三向一致 |
| run.sh | ae47ec9fd118cb4af79393d78f716dcbf18a68f9145bcdccf3d28f7479b8816f | 470 B，round 24 同构 |
| cpu_ref_f64_to_f32.py | 902e9d371524e2f3c7e93daac09ceb9c2491f063a7d14dd04746dd967f5e4679 | 与 round 24/25 逐字节一致 |
| diag_w0.py | 29487bc8913785cb34b5560df5d756e67c9635f56f4eff86871dd336e5f16d9b | numel=0 根因诊断 |
| diag_w0_output.txt | （见文件头注） | 诊断原始输出（转录恢复归档） |
| a_only_final_output.txt | （见文件头注） | A 段最终轮输出（转录恢复归档） |
| device_run_stdout.txt | （见文件头注） | SSH 侧 tail -120 捕获（含 [EXIT] rc=1 wall=13s 与 pid=242） |
| r6_final_state.txt | （见文件头注） | 结束时 r6/r5/容器/设备状态留档 |
| round26_premainfo.txt | （round26 目录外上级） | r6 装机后 git 状态记录 |

C3 源文件（r6 树内）：`src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py`，sha256 `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`（任务书要求值，精确匹配）。
