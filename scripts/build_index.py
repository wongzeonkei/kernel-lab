#!/usr/bin/env python3
"""从权威记录生成任务与实验索引。

输入（权威）：tasks/<task_id>/task.json、experiments/<task_id>/<run_id>.json
输出（派生）：reports/INDEX.md、reports/index.json

约定
----
* 输出里**不含生成时间**，同样输入必然得到逐字节相同的输出，便于 `--check` 在 CI 中比对。
* 合成（synthetic）记录单独成节，不进入任何成果统计。
* 历史转述（historical_report）与真实执行（actual）分节展示、分开计数：
  转述材料的数字不是本仓库跑出来的，混在一起就等于把别人的报告算成本轮成果。
* `kind` / `status` / `record_class` 三个维度分别展示，互不推导。
  `status: done` 只表示这一轮收尾，**不**被渲染成“适配成功”“优化成功”；
  唯一的验收口径是 `verification` 的 `correctness` / `performance` / `scope` 三个字段。
  本脚本不汇总“成功数”——现有字段不足以机器判定验收，硬凑一个数只会制造假信号。
* 本脚本只读记录、不执行记录中的任何命令。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = REPO_ROOT / "tasks"
RUNS_DIR = REPO_ROOT / "experiments"
REPORTS_DIR = REPO_ROOT / "reports"

INDEX_MD = REPORTS_DIR / "INDEX.md"
INDEX_JSON = REPORTS_DIR / "index.json"

CLASS_LABEL = {
    "actual": "真实执行",
    "historical_report": "历史转述",
    "synthetic": "合成示例",
}
OUTCOME_LABEL = {
    "keep": "保留",
    "reject": "拒绝",
    "revert": "回退",
    "blocked": "阻塞",
    "stop": "停止",
    "no_decision": "未决策",
}
CORRECT_LABEL = {"pass": "通过", "fail": "未通过", "not_run": "未执行"}
PERF_LABEL = {"accepted": "验收通过", "rejected": "未验收", "not_evaluated": "未评估"}
SCOPE_LABEL = {"within": "范围内", "exceeded": "超出范围", "not_checked": "未核对"}
KIND_LABEL = {
    "adaptation": "适配",
    "optimization": "优化",
    "workflow_drill": "流程演练",
}
STATUS_LABEL = {
    "planned": "计划中",
    "in_progress": "进行中",
    "blocked": "阻塞",
    "stopped": "已停止",
    "done": "已完成",
}


def load_dir_records(subdir: Path, pattern: str) -> list[tuple[Path, dict[str, Any]]]:
    out: list[tuple[Path, dict[str, Any]]] = []
    if not subdir.is_dir():
        return out
    for path in sorted(subdir.glob(pattern)):
        try:
            with path.open("r", encoding="utf-8") as fh:
                out.append((path, json.load(fh)))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def build() -> dict[str, Any]:
    tasks: dict[str, dict[str, Any]] = {}
    for path, data in load_dir_records(TASKS_DIR, "*/task.json"):
        tid = data.get("task_id") or path.parent.name
        tasks[tid] = data

    runs_by_task: dict[str, list[dict[str, Any]]] = {tid: [] for tid in tasks}
    all_runs: list[dict[str, Any]] = []
    for _path, data in load_dir_records(RUNS_DIR, "*/*.json"):
        tid = data.get("task_id")
        all_runs.append(data)
        if tid in runs_by_task:
            runs_by_task[tid].append(data)

    for tid in runs_by_task:
        runs_by_task[tid].sort(key=lambda r: (r.get("round") or 0, str(r.get("run_id"))))

    task_rows: list[dict[str, Any]] = []
    for tid in sorted(tasks):
        task = tasks[tid]
        runs = runs_by_task.get(tid, [])
        latest = runs[-1] if runs else None
        op = task.get("operator") or {}
        target = task.get("target") or {}
        perf = (latest or {}).get("performance") or {}
        verification = (latest or {}).get("verification") or {}
        decision = (latest or {}).get("decision") or {}

        evidence_ids: list[dict[str, Any]] = []
        for run in runs:
            for ev in run.get("evidence", []):
                evidence_ids.append(
                    {
                        "evidence_id": ev.get("evidence_id"),
                        "run_id": run.get("run_id"),
                        "kind": ev.get("kind"),
                        "available": bool(ev.get("available")),
                        "read": bool(ev.get("read")),
                        "location_type": ev.get("location_type"),
                        "location": ev.get("location"),
                    }
                )

        task_rows.append(
            {
                "task_id": tid,
                "title": task.get("title"),
                "kind": task.get("kind"),
                "record_class": task.get("record_class"),
                "operator": op.get("name"),
                "source_repo": op.get("source_repo"),
                "backend": target.get("backend"),
                "device": target.get("device"),
                "status": task.get("status"),
                "rounds": len(runs),
                "latest_run": (latest or {}).get("run_id"),
                "latest_round": (latest or {}).get("round"),
                "latest_decision": decision.get("outcome"),
                "latest_reason": decision.get("reason"),
                "correctness": verification.get("correctness"),
                "performance": verification.get("performance"),
                "scope": verification.get("scope"),
                "speedup": perf.get("speedup"),
                "blocked_by": list(task.get("blocked_by") or []),
                "next_step": task.get("next_step"),
                "evidence": evidence_ids,
            }
        )

    actual = [r for r in task_rows if r["record_class"] == "actual"]
    historical = [r for r in task_rows if r["record_class"] == "historical_report"]
    synthetic = [r for r in task_rows if r["record_class"] == "synthetic"]
    # 非合成 = 实际执行 + 历史转述。多后端视图与证据入口按这个口径聚合。
    non_synthetic = [r for r in task_rows if r["record_class"] != "synthetic"]

    # 同一算子的多后端视图
    by_operator: dict[str, list[dict[str, Any]]] = {}
    for row in non_synthetic:
        by_operator.setdefault(str(row["operator"]), []).append(row)

    return {
        "stats": {
            "tasks_total": len(task_rows),
            # tasks_real 保留为“非合成任务”的合计，供既有消费方使用；
            # actual 与 historical 必须分开看，不能合并成一个成果数。
            "tasks_real": len(non_synthetic),
            "tasks_actual": len(actual),
            "tasks_historical": len(historical),
            "tasks_synthetic": len(synthetic),
            "runs_total": len(all_runs),
            "runs_actual": sum(1 for r in all_runs if r.get("record_class") == "actual"),
            "runs_historical": sum(
                1 for r in all_runs if r.get("record_class") == "historical_report"
            ),
            "runs_synthetic": sum(1 for r in all_runs if r.get("record_class") == "synthetic"),
        },
        "tasks": task_rows,
        "operators": {k: v for k, v in sorted(by_operator.items())},
    }


def _esc(value: Any) -> str:
    if value is None or value == "":
        return "—"
    text = str(value).replace("|", "\\|").replace("\n", " ")
    return text


def _acceptance(row: dict[str, Any]) -> str:
    """把三个独立维度拼成一句可读的验收摘要（只展示，不判定）。

    顺序固定为 正确性 / 性能 / 范围，缺字段写“—”。
    三项分别对应 run.verification 的同名子字段，互不顶替：
    正确性通过不代表性能验收，性能验收也不代表改动范围受控。
    脚本不在此生成“成功 / 失败”字样，因为现有字段不足以机器判定验收。
    """
    return " / ".join(
        (
            CORRECT_LABEL.get(row.get("correctness"), "—"),
            PERF_LABEL.get(row.get("performance"), "—"),
            SCOPE_LABEL.get(row.get("scope"), "—"),
        )
    )


TASK_TABLE_HEADER = (
    "| 任务 | 算子 | 后端 / 卡型 | 类型 | 证据类别 | 状态 | 轮次 | 最新决策 | "
    "验收摘要（正确性 / 性能 / 范围） | 下一步 |"
)
TASK_TABLE_DIVIDER = "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"


def _task_table_lines(rows: list[dict[str, Any]]) -> list[str]:
    out = [TASK_TABLE_HEADER, TASK_TABLE_DIVIDER]
    for t in rows:
        decision = OUTCOME_LABEL.get(t["latest_decision"], "—")
        if t["latest_decision"]:
            decision = f"{decision}（R{t['latest_round']}）"
        out.append(
            "| `{tid}` | {op} | {backend} / {device} | {kind} | {cls} | {status} | {rounds} | "
            "{decision} | {accept} | {next} |".format(
                tid=_esc(t["task_id"]),
                op=_esc(t["operator"]),
                backend=_esc(t["backend"]),
                device=_esc(t["device"]),
                kind=KIND_LABEL.get(t["kind"], _esc(t["kind"])),
                cls=CLASS_LABEL.get(t["record_class"], _esc(t["record_class"])),
                status=STATUS_LABEL.get(t["status"], _esc(t["status"])),
                rounds=t["rounds"],
                decision=_esc(decision),
                accept=_esc(_acceptance(t)),
                next=_esc(t["next_step"]),
            )
        )
    return out


def render_md(index: dict[str, Any]) -> str:
    stats = index["stats"]
    lines: list[str] = []
    add = lines.append

    add("# kernel-lab 索引")
    add("")
    add("> 本文件由 `scripts/build_index.py` 从 `tasks/` 与 `experiments/` 生成，请勿手改。")
    add("> 命令：`python scripts/build_index.py`（`--check` 仅比对不写盘）。")
    add("")

    non_synthetic = [t for t in index["tasks"] if t["record_class"] != "synthetic"]
    actual_rows = [t for t in index["tasks"] if t["record_class"] == "actual"]
    historical_rows = [t for t in index["tasks"] if t["record_class"] == "historical_report"]

    add("## 统计")
    add("")
    add("| 项 | 数量 |")
    add("| --- | --- |")
    add(f"| 任务总数 | {stats['tasks_total']} |")
    add(f"| 其中实际执行任务（actual） | {stats['tasks_actual']} |")
    add(f"| 其中历史转述任务（historical_report，不计入实际执行成果） | {stats['tasks_historical']} |")
    add(f"| 其中合成示例任务（synthetic，不计入成果） | {stats['tasks_synthetic']} |")
    add(f"| 实验记录总数 | {stats['runs_total']} |")
    add(f"| 实际执行记录 | {stats['runs_actual']} |")
    add(f"| 历史转述记录 | {stats['runs_historical']} |")
    add(f"| 合成示例记录 | {stats['runs_synthetic']} |")
    add("")
    add(
        "这里**没有**“适配成功数”“优化成功数”两行，是刻意的："
        "`kind`、`status`、`verification` 是三个独立维度，"
        "把 `status: done` 折算成一次成功，等于用“任务收尾”冒充“验收通过”。"
    )
    add("")

    add("## 任务总览（实际执行）")
    add("")
    add(
        "> `类型` 是工作类型：适配 = `adaptation`（能不能在指定后端跑对），"
        "优化 = `optimization`（相对固定基线能快多少），流程演练 = `workflow_drill`（只验工具链）。"
    )
    add("> `状态` 是这一轮进展，不是验收结论；`status: done` 只表示收尾。")
    add("> `验收摘要` 三项独立，任一项成立都不代表其余成立。")
    add("")
    if not actual_rows:
        add("_暂无实际执行任务。_")
    else:
        lines.extend(_task_table_lines(actual_rows))
    add("")

    add("## 历史转述任务（不计入实际执行成果）")
    add("")
    add(
        "> 这些任务的原始材料由别人或早先跑出，本仓库只做转述与复核登记。"
        "它们可以有自己的结论，但**不进入**实际执行成果统计，"
        "也不能当作本轮的设备证据或性能证据。"
    )
    add("")
    if not historical_rows:
        add("_暂无历史转述任务。_")
    else:
        lines.extend(_task_table_lines(historical_rows))
    add("")

    add("## 同一算子的多后端视图")
    add("")
    multi = {op: rows for op, rows in index["operators"].items() if len(rows) > 1}
    if not multi:
        add("_当前每个算子只在一个后端上有任务。索引按 operator 聚合，出现第二个后端时会自动列在此处。_")
    else:
        add("| 算子 | 后端 | 卡型 | 任务 | 状态 |")
        add("| --- | --- | --- | --- | --- |")
        for op in sorted(multi):
            for row in multi[op]:
                add(
                    f"| {_esc(op)} | {_esc(row['backend'])} | {_esc(row['device'])} | "
                    f"`{_esc(row['task_id'])}` | {STATUS_LABEL.get(row['status'], _esc(row['status']))} |"
                )
    add("")

    add("## 阻塞与停止")
    add("")
    blockers: list[str] = []
    for t in non_synthetic:
        for item in t["blocked_by"]:
            blockers.append(f"- `{t['task_id']}`：{item}")
        if t["latest_decision"] == "blocked" and t["latest_reason"]:
            blockers.append(f"- `{t['task_id']}`：{t['latest_reason']}")
    if blockers:
        lines.extend(blockers)
    else:
        add("_无。_")
    add("")

    add("## 证据入口")
    add("")
    any_ev = False
    for t in non_synthetic:
        if not t["evidence"]:
            continue
        any_ev = True
        add(f"**`{t['task_id']}`**")
        add("")
        add("| 证据 | 来源类别 | 位置 | 类型 | 已读到 | 可达 |")
        add("| --- | --- | --- | --- | --- | --- |")
        for ev in t["evidence"]:
            add(
                "| `{eid}` | {src} | {loc} | {kind} | {read} | {avail} |".format(
                    eid=_esc(ev["evidence_id"]),
                    src=_esc(ev["location_type"]),
                    loc=_esc(ev["location"]),
                    kind=_esc(ev["kind"]),
                    read="是" if ev["read"] else "否",
                    avail="是" if ev["available"] else "否",
                )
            )
        add("")
    if not any_ev:
        add("_暂无可索引证据。_")
        add("")

    synthetic = [t for t in index["tasks"] if t["record_class"] == "synthetic"]
    add("## 合成示例（不计入成果）")
    add("")
    if not synthetic:
        add("_无。_")
    else:
        add(
            "以下记录仅用于离线测试与格式演示。它们的“通过”**不代表**任何真实适配或优化成果。"
        )
        add("")
        add("| 任务 | 算子 | 后端 / 卡型 | 类型 | 轮次 | 最新决策 | 验收摘要（正确性 / 性能 / 范围） |")
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for t in synthetic:
            add(
                "| `{tid}` | {op} | {backend} / {device} | {kind} | {rounds} | {decision} | {accept} |".format(
                    tid=_esc(t["task_id"]),
                    op=_esc(t["operator"]),
                    backend=_esc(t["backend"]),
                    device=_esc(t["device"]),
                    kind=KIND_LABEL.get(t["kind"], _esc(t["kind"])),
                    rounds=t["rounds"],
                    decision=OUTCOME_LABEL.get(t["latest_decision"], "—"),
                    accept=_esc(_acceptance(t)),
                )
            )
    add("")

    add("## 读法")
    add("")
    add("- **类型 / 状态 / 证据类别** 是三个独立维度，见 `docs/workflow.md` §2.2。")
    add("  `类型` 是工作类型，`状态` 是这一轮进展，`证据类别` 是材料从哪来。")
    add("  `status: done` 只表示这一轮收尾，**不**等于适配成功、优化成功或验收通过。")
    add("- **正确性 / 性能 / 范围** 是三个独立字段，任一为“通过”都不代表其余通过。")
    add("- **优化任务未达目标**是合法收尾：可能出现 `状态 已完成` 配 `性能 未验收`。")
    add("  那表示“用证据停下”，不表示“优化成功”，也不表示“优化失败”。")
    add("- **CI 绿色** 只代表记录与工具检查通过，不代表任何硬件验收。")
    add("- **历史转述**记录的数字不是本仓库跑出来的，只作材料引用，不作本轮实测。")
    add("- **真实执行**记录也不自动等于验收通过：仍要看 `验收摘要` 三项是否齐全。")
    add("- 未执行写 `null`，不写 `0`；缺失的退出码保持未知，不补 `0`。")
    add("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 kernel-lab 任务与实验索引")
    parser.add_argument(
        "--check",
        action="store_true",
        help="只比对已提交的索引是否与记录一致，不写文件（不一致时退出码 1）",
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    index = build()
    md = render_md(index)
    js = json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    if args.check:
        problems: list[str] = []
        for path, expected in ((INDEX_MD, md), (INDEX_JSON, js)):
            rel = path.relative_to(REPO_ROOT).as_posix()
            if not path.is_file():
                problems.append(f"缺少 {rel}，请运行 python scripts/build_index.py")
                continue
            actual = path.read_text(encoding="utf-8")
            if actual != expected:
                problems.append(f"{rel} 与当前记录不一致，请重新生成后提交")
        if problems:
            for p in problems:
                print(f"[ERROR] {p}", file=sys.stderr)
            return 1
        if not args.quiet:
            print("索引与记录一致。")
        return 0

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_MD.write_text(md, encoding="utf-8", newline="\n")
    INDEX_JSON.write_text(js, encoding="utf-8", newline="\n")
    if not args.quiet:
        print(f"已生成 {INDEX_MD.relative_to(REPO_ROOT)} 与 {INDEX_JSON.relative_to(REPO_ROOT)}")
        print(
            "  任务 {tasks_total} 条（实际执行 {tasks_actual}，历史转述 {tasks_historical}，"
            "合成 {tasks_synthetic}），实验记录 {runs_total} 条".format(**index["stats"])
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
