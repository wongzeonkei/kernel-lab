# round 27 — C3 补跑（BI-V150，corex 4.4.0）：空载荷自证修正后补跑全过，诊断覆盖补齐

- 日期：2026-12-01（round 27）
- 候选：C3（round 25 离线验证、round 26 已执行覆盖 75/75 的完整整数域转换，源码 sha256 `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`，**本轮零改动**）
- 工作树：`<DATA>/repos/FG-vllm-cand-r6`（detached HEAD = C1 提交 `12e1599634bc7552f5a82be3cc3e77e1c5ceded1`；C3 仍为未提交改动，恰好 1 文件；结束复核与预检逐字节一致）
- 一句话结果：**树外脚本按 numel 分支修正空载荷自证（A 段 CPU 自检 8/8，含新增 A8 空形状自证与两类故障注入可检出）后，唯一一次设备补跑（单 GPU Python 进程 pid=136、脚本耗时 11.7 s、rc=0、外层 wall 13 s）39 条记录 OK=39 FAIL=0 SKIP=0——round 26 首错对象 `specials/src_short(c8,w0)` 真正执行到 kernel 且通过，20 项未执行清单全部补齐（含 strided v2、benchmark 真实路径、packrank、空输入、512×4×1025、dtype 委托逐位）。C3 的诊断覆盖补齐（round 26 已执行 75/75 + 本轮 22/22，两轮合并口径，不冒充一次全量运行）；triton 编译产物 22 目录 176 文件随日志归档；容器已清理；公共接入最终补丁已备妥供审阅（未应用）。**

---

## 1. 目标与范围（用户任务书口径）

修复 round 26 首错的脚本自证边界缺陷（`torch 2.7.1` 对 numel=0 张量 `data_ptr()` 返回 0，使 v2 meta 检查的指针算术等式在空载荷必然失败），并补跑 round 26 因首错停止而未执行的 20 项 + w0 本身。

- 基线 `117c0534320c8501e9b099447453d8e059204320` 不动；r6 HEAD `12e1599…`、C3 SHA256 `197da11f…` 全程不变；不改算子代码、不产生 C4；只修改树外回归脚本。
- round 26 原件（`regress_c3.py` sha `12809151…`）及其失败记录与哈希保留，不覆盖。
- 公共 hook/tests/benchmark/reference/分派/CI/依赖/底层运行栈继续冻结；不推送、不创建 PR。
- 一个候选、一个 GPU Python 进程、不得重跑；首个失败出现即停止，不现场修出新候选。

## 2. 现场预检（全绿后才建容器；SSH 形态 = round 26 实际成功形态逐字复用）

| 预检项 | 结果 |
|---|---|
| 宿主 | `biv150-host-a`（授权宿主；宿主时钟 UTC，预检时刻 2026-12-01T01:44:37Z） |
| 镜像 | `flagos-runtime-iluvatar-corex4.4.0:2.1.2`，完整 Image ID `sha256:eef087a8beae5154096175eaf65c8fc8fee33b8d30ace659af6e0f5831538e55`（精确匹配 round 24/26 同一镜像） |
| r6 HEAD | `12e1599634bc7552f5a82be3cc3e77e1c5ceded1`，porcelain 恰 1 行 `M src/flaggems_vllm/runtime/backend/_iluvatar/private_kernels.py` |
| C3 SHA256 | `197da11f07c1904f6bb88c9490609069dd02aaf73747fa8347ed9e9a1205b048`（预检、设备脚本 A1、结束复核三处一致） |
| worktrees | 4 个完好：FG-vllm（72e4f51）/ FG-vllm-117c053（基线）/ FG-vllm-cand-r5（C2 原样）/ FG-vllm-cand-r6 |
| 授权卡 | 只用物理卡 6（`/dev/iluvatar6`，507,6；容器 `--device` 传递 + `CUDA_VISIBLE_DEVICES=0`/`ILUVATAR_VISIBLE_DEVICES=0` ⇒ 容器内逻辑 0 = 物理卡 6，round 26 同形态）；卡 7 备用亦空闲 |
| 卡占用 | 建容器前 `fuser -v /dev/iluvatar6`、`/dev/iluvatar7` 均 rc=1（无进程） |
| 残留容器 | 无任何 r2x_c3 容器（round 26 清理确认） |

预检原始输出：`evidence_2026-11-27/round27/premainfo.txt`（sha `d963d936…`）。连接零失败（唯一一次传输事故为本地命令构造丢引号致 bastion 拒绝，未触达宿主、未产生部分状态；正确通道重传后双向哈希一致，见 §4）。

## 3. 空载荷自证修正（regress_c3_resume.py，树外，最小 diff）

以 round 26 `regress_c3.py`（sha `12809151…`，保留未动）为基线复制后 6 处手术编辑，产出 `regress_c3_resume.py`（sha256 `a99c1d252f46e9d40751e08a91c1dbe10b29a0f276deee0635168d9ee1f764c6`，本地/远端逐字节一致）；与 round 26 原件的完整 diff = `resume_vs_r26.diff`（247 行，+133/−31，sha `36c4af9c…`）。

**核心修正（任务书二节）**——`make_f64_payload_v2` 的 meta 检查按 numel 分支，**不整体设 True、不跳过 w0、不把 w0 改为通过**：

```python
f64 = dev.view(torch.float64).as_strided((rows, cols), (roww, 1), off)
if rows and cols:
    # numel>0：保留原有全部检查（含 data_ptr 偏移等式）。
    meta_ok = (
        f64.stride() == (roww, 1)
        and int(f64.storage_offset()) == off
        and int(f64.element_size()) == 8
        and f64.data_ptr() == dev.data_ptr() + off * 8
        and f64.untyped_storage().data_ptr() == dev.untyped_storage().data_ptr()
    )
else:
    # numel==0：torch 2.7.1 对空张量 data_ptr() 返回 0（round26 首错根因），
    # 偏移等式不适用；但仍核对 dtype/元素宽度/shape/stride/storage_offset/
    # 底层存储身份/存储内容与哨兵（storage_equal 含 17 尾部哨兵整块回读；
    # gather_equal 为独立整数地址 gather）。
    meta_ok = (
        f64.dtype == torch.float64
        and int(f64.element_size()) == 8
        and tuple(f64.shape) == (rows, cols)
        and f64.stride() == (roww, 1)
        and int(f64.storage_offset()) == off
        and f64.untyped_storage().data_ptr() == dev.untyped_storage().data_ptr()
        and storage_equal
        and gather_equal
    )
```

- `run_case` 的自证门 `storage_equal and gather_equal and meta_ok and elem==8` **不变**——空载荷用例由此真正走到 kernel（w0 的输出检查沿用既有 expected/compare_bits/输入不变性逻辑：padding 全 `0xFF800000`、ids 除 rank 列外全 0、输入 int64 整块不变）。
- 其余 5 处编辑：docstring 更新为补跑说明；`R26_A_ONLY` → `R27_A_ONLY`；新增 **A8** CPU 自检（见 §5）；`run_all` → `run_resume`（补跑清单顺序，见 §6）；main() 三小改（`ref(cpu)=` 标注明确 ref 是 CPU 参考非设备读数；覆盖打印改为信息性声明，不冒充全量）。
- round 26 已验证的其他检查（五项修正、60 位型、首错 ABORT、DEADLINE=540s、C3_SHA256 硬核对）原样保留；round 26 已过 75 项保留原归属，不重跑。

## 4. 容器与执行通道

- 容器 `r27_c3`（id `f1d8f87c67c0…`，非特权）：`--network host`（宿主 docker0 损坏既有规避）、`--shm-size 8g`、`--device /dev/iluvatar6` + `--device /dev/itrctl`、`CUDA_VISIBLE_DEVICES=0`/`ILUVATAR_VISIBLE_DEVICES=0`、`-v <DATA>:/work`、镜像同 §2；设备节点核验（iluvatar6=507,6 / itrctl=506,0）。
- 容器内恢复 pytest 9.2.0（B0 自报真实模块路径）；远端 `run_r27/` 由 `run_r26/` 复制 `cpu_ref_f64_to_f32.py`（sha `902e9d37…` 双向一致）。
- 脚本上传走 base64 通道（scp 不接受用户名含 `#`，round 26 已验证方式）：`regress_c3_resume.py` 远端 sha = `a99c1d25…` ✅；`run.sh`（RUN_DIR=<RUN_DIR_R27>、tee regress_c3_resume.log、`timeout --kill-after=5s 600s`）远端 sha = `dfcacae4…` ✅。
- 传输事故记录（据实）：首轮上传命令本地构造时用户名丢引号，`#` 后半截被 bash 注释、以错误用户 `<SSH_LOGIN_USER>` 连接 bastion 被拒（`Connection closed by remote host`、exit 255，**未触达宿主**）；该错误连接曾留下 48,513/57,541 B 截断副本，被正确通道的完整上传覆盖，最终远端哈希与本地一致。

## 5. A 段 CPU 自检（R27_A_ONLY=1，容器内单进程，不触碰设备）

**8/8 全过（A_ONLY_RC=0）**，输出正本 `a_only_output.txt`（sha `db3dc284…`）。round 26 已过的 A1（C3 哈希）、A2（双参考 59 样本）、A3（strided 语义）、A0（绑定）、A4a–A4g（适配器定位）、A5（60 位型 torch-CPU ≡ 双参考）、A6（期望重建）、A7（v2 干跑）全部复验通过。**新增 A8（本轮修正的专项自证）**：

| A8 检查 | 结果 |
|---|---|
| w0 现场 (6,0) dense 空载荷 meta 自证 | True |
| (6,0) strided（roww=3 off=3）空载荷 meta 自证 | True（stride=(3,1) 保留） |
| (0,0) 空载荷（empty/n0 现场形状）meta 自证 | True（**待验证假设「as_strided (0,0) 保留给定 stride」成立**，stride=(0,1)） |
| 故障注入 1：篡改 dev[7]=12345 后整块回读 | 可检出（内容/哨兵比较器仍能发现错误） |
| 故障注入 2：构造 (6,4)/(5,1)/off=2 错位视图 | 可检出（stride/offset 不符仍能发现） |
| 非空对照：numel>0 分支 data_ptr 偏移等式 | 成立（原检查原样保留） |

任务书「先在 CPU 检查现有待测空形状和非空形状、确认比较器仍能发现错误」据此落实；**修正通过后直接上卡，未等中间确认**。

## 6. 唯一一次设备补跑（run.sh，600s 上限）

命令形态：`docker exec r27_c3 bash <RUN_DIR_R27>/run.sh`（内部 `timeout --kill-after=5s 600s env PYTHONPATH="/opt/flagtree:$FG_REPO/src:$FG_REPO" /flagos/bin/python3 -u "$RUN_DIR/regress_c3_resume.py" 2>&1 | tee …`）。**rc=0、wall=13s、脚本耗时 11.7s、设备进程数 1（pid=136）、A+B 同一进程**。执行顺序 = 会话控制 → 8 组补跑清单：

| # | 用例 | 结果（ids/probs/输入不变） |
|---|---|---|
| 0 | control/n1k1c1/`0xBFE5DCF6E0000000`（r19 原始失败值会话控制） | ✅ ref(cpu)=`0xBF2EE7B7` |
| ① | **specials/src_short(c8,w0)**（round 26 首错对象；br=1 block=8 stride0=0） | ✅ **真正执行到 kernel**，ids=OK probs=OK 输入不变=True |
| ② | specials/调优入口 [tuner]（pack_rank=True） | ✅ best=BLOCK_ROWS:32, WARPS:4 |
| ③ | PACK_RANK 六项：c6(true) / c6-ragged-br2 / c8(false) / c21(true) / c64(false)-br4 / c1 | ✅ 6/6 |
| ④ | empty/n0（counts=[]）+ empty/total0（counts=[0,0,0,0]） | ✅ 2/2 |
| ⑤ | strided/f64(v2)（off=3）+ strided/f64/ragged/br2 | ✅ 2/2（输入自证与候选结果分别核对） |
| ⑥ | ext/512×4×1025（block=2048） | ✅ |
| ⑦ | dtype/f16、bf16、f32 委托逐位一致 | ✅ 3/3 |
| ⑧ | benchmark 真实 make_case/run_candidate/check_case：f64/min、f64/strided、f64/pad、f64/truncate、f32/min | ✅ 5/5 |

B0 环境快照：torch 2.7.1 / triton 3.6.0 / device=cuda vendor=iluvatar / acc=Iluvatar BI-V150 OAM / pytest 9.2.0 / tuned_configs(pack_logprobs) 9 条原样。B1 绑定级命中：链 A / 链 B 均 True（进程内绑定，仓库文件未修改）。

**汇总（分类计数）**：CPU 检查 OK=15（A1/A2/A3/A0/A4×7/A5/A6/A7/A8）+ 输入/环境自证 OK=2（B0/B1）+ 设备结果检查 OK=22（上表）+ 覆盖统计 OK=0（信息性，不冒充）= **记录总数 39（OK=39 FAIL=0 SKIP=0）**。脚本尾行自报：「补跑清单执行完毕（round26 已过 75 项保留原归属；本轮结果不冒充一次全量运行）」「本轮位型触碰 60 个（round26 已达 60/60）」。首错停止机制未触发；无重跑。

## 7. 覆盖口径（不冒充全量）

- round 26 已执行且通过的 75 项设备结果检查**保留 round 26 归属**，本轮不重跑、不重复计数；round 26 的失败记录（w0 造数自证 meta=False）与脚本原件按哈希原样保留。
- 本轮 22 项是 round 26 因首错停止而未执行清单 + w0 本身的补齐；两轮合并后 C3 的诊断覆盖完整：**75 + 22 = 97 项设备结果检查全过（两轮、两个脚本版本、各一次执行）**。
- 正确性结论按用户口径只表述为「C3 的诊断覆盖补齐」；不宣称全量通过、不构成官方验收（正式验收仍由公共接入获准后的 `/flagos/bin/flagos-optest` 两阶段完成）。

## 8. 编译产物取证（随日志保存，不为产物重编或重跑）

设备运行后、删容器前，容器 `<TRITON_CACHE>` 中 grep 到 **22 个含 `_pack_logprobs_kernel` 的编译目录**（每目录 `.cubin/.asm/.llir/.ttir/.ttgir/.source/.json/__grp__.json`），tar 打包（198 条目 / 176 文件 / 456,823 B）经 base64 通道取回，双向 sha256 一致 = `80633a7a8308a7d61feb6156ca2cae69bc8de937606541cd63fabecfe1ef67a8`；本地解包留档 `triton_cache/`（22 目录 176 文件）。**未为取证执行任何额外编译或重跑。**

## 9. 清理与最终状态

- 容器 `r27_c3` 已删除（`docker rm -f` 后 `docker ps -a` 无 r27 容器）；`fuser -v /dev/iluvatar6`、`/dev/iluvatar7` 清理后均 rc=1（无占用）；宿主无 `regress_c3_resume|run_r27` 残留进程。
- r6 结束复核：HEAD `12e1599…` 不变、porcelain 恰 1 行、C3 sha `197da11f…` 不变（设备回归零改动仓库）；round 26 原件远端 sha 复核 = `12809151…` 不变。
- 远端 `run_r27/` 保留（regress_c3_resume.py / run.sh / cpu_ref / 两个日志，与本地哈希一致）；清理证据 = `cleanup_evidence.txt`（sha `a5fe831a…`）。

## 10. 定性与下一步

- **本轮确认：C3 的诊断覆盖补齐**——空载荷自证缺陷是脚本侧边界问题（round 26 已定性），修正后 w0 用例真正执行且通过；round 26 未执行的 20 项全部补齐通过。C3 源码零改动（sha `197da11f…` 三处复核一致），公共文件零改动，未推送、未开 PR。
- **公共接入最终补丁已备妥供审阅**（`iluvatar-gso-corex440-r27-public-hook-final.md` + 可 apply 的 `iluvatar-gso-corex440-r27-public-hook.patch`，基于 round 24 单点绑定草案升级）：`ops/batch_shard.py` 末尾一处工厂绑定，`vendor_name != "iluvatar"` 时原样返回。**未应用**——应用与正式验收（`/flagos/bin/flagos-optest` 两阶段）待授权后执行。
- baseline/speedup 继续为 null（正确性补跑轮，无计时，无同卡 vLLM 参考实现可作 baseline）。
- 台账：`R-iluvatar-gso-corex440-008.json`（outcome=keep；correctness=not_run——按校验器口径无 pytest 套件计数，且用户口径只确认诊断覆盖补齐；详见该记录 notes）。

## 11. 产物哈希表（本地受控归档 `evidence_2026-11-27/round27/`）

| 文件 | sha256 | 说明 |
|---|---|---|
| regress_c3_resume.py | `a99c1d25…f764c6` | 57,541 B 补跑脚本（6 处手术编辑；本地=远端） |
| resume_vs_r26.diff | `36c4af9c…77e8c` | 247 行 vs round 26 原件（+133/−31） |
| run.sh | `dfcacae4…e72a66` | 484 B 执行入口（RUN_DIR=run_r27；本地=远端） |
| premainfo.txt | `d963d936…b2366a` | 预检原始输出 |
| a_only_output.txt | `db3dc284…add92` | A 段 CPU 自检正本（11,964 B，tee 落盘） |
| device_run_stdout.txt | `f3127e43…4c93e` | 设备补跑完整 stdout（含 [EXIT] rc=0 wall=13s；无截断） |
| regress_c3_resume.log | `120847fa…f981e` | 设备 tee 正本（17,776 B；与远端一致） |
| pack_triton_cache.tar.gz | `80633a7a…67a8` | 22 目录/176 文件编译产物（与远端一致） |
| cleanup_evidence.txt | `a5fe831a…bb2c4` | 清理证据 |
| triton_cache/（解包） | — | 176 文件（`.cubin/.asm/.llir/.ttir/.ttgir/.source/.json`） |

round 25/26 既有归档（C3 源 `197da11f…`、c3_vs_base.diff `bfbe4e42…`、cpu_ref `902e9d37…`、round 26 全套）原样未动。
