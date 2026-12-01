# evidence/ — 证据产物与指针规则

本目录存放**可以公开**的证据产物；不可公开的原始证据只在 `run.json` 的 `evidence[]`
里保留脱敏指针。

## 三种来源

| `location_type` | 含义 | 如何处理 |
| --- | --- | --- |
| `repo_artifact` | 文件就在本仓库 `evidence/` 下 | 校验器会核对存在性与 `sha256` |
| `controlled_store` | 位于受控存储（本地实验目录、内部归档） | 只记录脱敏标识与哈希，**不入库** |
| `external_ref` | 外部系统（如 CI 运行页） | 只记录不含凭据的引用 |
| `none` | 证据缺失 | 必须 `available: false`，并写 `kind: absent` |

## 硬性规则

1. **公开仓库不放原始日志**：公司内部日志、连接信息、镜像内网地址、堡垒机标识一律不入库。
2. 每条证据必须有 `kind`（`raw_log` / `summary_report` / `report_transcript` / `absent`）、
   `read`（本轮是否实际读到）、`available`（当前位置是否仍可达）。
3. 不可达的历史证据可以记录其**转述结论**，但记录必须标
   `provenance.original_evidence_reviewed: false`，且不得标记性能验收通过。
4. 未知哈希写 `null`，不要用全 0 的假哈希占位。
5. 大文件（`.log`、`.ptx`、`.fatbin` 等）已被 `.gitignore` 排除，需要长期保存时请归档到受控存储，
   在这里只留下指针 + 哈希。

## 命名

`<task_id>-<用途>.<ext>`，例如 `synthetic-toy-add-bench-note.md`。

## 现有产物

| 文件 | 说明 |
| --- | --- |
| `synthetic-toy-add-bench-note.md` | 合成样例：构造的计时数字与故意留下的口径缺口 |
| `synthetic-kda-contract-drill-dryrun-transcript.md` | KDA 无设备演练实录：命令、退出码、输出摘要、两条受控失败 |
| `synthetic-kda-contract-drill-skill-application.md` | 三项技能在本轮的实际应用：lab-plan / lab-debug / lab-verify 的输入输出与未验证项 |
| `iluvatar-gso-corex440-r18-optest-transcript.md` | 真机实录：BI-V150 / COREX 4.4.0 上官方 flagos-optest 两阶段（accuracy Passed 99/119、benchmark 1 failed）与 7 份原始产物的指针 + 哈希 |
| `iluvatar-gso-corex440-r19-fp64-probe.md` | 真机实录：`_pack_logprobs_kernel` FP64 首错定位（四组取值、哨兵、分段排除，未区分 load 与 cast） |

> 上表中除合成样例外，机器绝对路径、主机名与设备 UUID 均已替换为
> `<KDA_ROOT>` / `<DRILL_WS>` / `<WS_FAIL>` / `<FG_REPO>` / `<RUN_DIR>` / `<CONTROLLED_STORE>` 等占位符。
> 完整日志留在仓库外，本仓库只存脱敏转录与其 `sha256`。
