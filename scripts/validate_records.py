#!/usr/bin/env python3
"""kernel-lab 记录校验器。

职责
----
1. 用 JSON Schema（jsonschema 库，Draft 2020-12）做结构校验。
2. 在结构之外做语义校验：引用关系、计数自洽、声明与证据是否匹配、
   收益算术、跨卡冒用、冻结路径越界、路径非法、重复 ID。

安全边界
--------
记录里的 ``commands[].argv_text`` 只作为**文本**读取并展示，
本模块从不用 shell 执行它，也不做任何字符串拼接后求值。
校验器不联网、不连设备、不读记录中声明的仓库外部路径。

用法
----
    python scripts/validate_records.py
    python scripts/validate_records.py --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = REPO_ROOT / "tasks"
RUNS_DIR = REPO_ROOT / "experiments"
SCHEMAS_DIR = REPO_ROOT / "schemas"

LATENCY_UNITS = {"ms", "us", "ns", "s"}
REL_TOL = 0.005          # 加速比相对容差 0.5%
PCT_TOL = 0.5            # 百分比绝对容差 0.5 个百分点

_WIN_DRIVE = re.compile(r"^[A-Za-z]:")
_SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "疑似私钥"),
    (re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{20,}"), "疑似 GitHub token"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "疑似 AWS access key"),
    (re.compile(r"(?i)\b(password|passwd|token|secret)\s*[:=]\s*[^\s\"',]{6,}"), "疑似明文凭据"),
    (re.compile(r"[a-z]+://[^\s/@:]+:[^\s/@]+@"), "疑似带凭据的 URL"),
]


# --------------------------------------------------------------------------
# 结果容器
# --------------------------------------------------------------------------
@dataclass
class Issue:
    level: str          # "error" | "warning"
    code: str
    where: str
    message: str

    def render(self) -> str:
        return f"[{self.level.upper():7}] {self.where}: {self.message}  ({self.code})"


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    task_count: int = 0
    run_count: int = 0

    def error(self, code: str, where: str, message: str) -> None:
        self.issues.append(Issue("error", code, where, message))

    def warn(self, code: str, where: str, message: str) -> None:
        self.issues.append(Issue("warning", code, where, message))

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warning"]


# --------------------------------------------------------------------------
# 工具函数
# --------------------------------------------------------------------------
def safe_rel_path(value: str) -> bool:
    """仓库相对路径是否合法：不能是绝对路径、不能含 .. 段、不能带盘符。"""
    if not isinstance(value, str) or not value.strip():
        return False
    if value.startswith(("/", "\\")):
        return False
    if _WIN_DRIVE.match(value):
        return False
    parts = value.replace("\\", "/").split("/")
    return ".." not in parts


def under_any(path: str, prefixes: Iterable[str]) -> bool:
    norm = path.replace("\\", "/").strip("/")
    for raw in prefixes:
        if not isinstance(raw, str) or not raw.strip():
            continue
        p = raw.replace("\\", "/").strip("/")
        if norm == p or norm.startswith(p + "/"):
            return True
    return False


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path, report: Report, where: str) -> dict[str, Any] | None:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        report.error("json-unreadable", where, f"无法解析为 JSON：{exc}")
        return None
    if not isinstance(data, dict):
        report.error("json-not-object", where, "顶层必须是 JSON 对象")
        return None
    return data


def scan_secrets(text: str, report: Report, where: str) -> None:
    for pattern, label in _SECRET_PATTERNS:
        if pattern.search(text):
            report.error("secret-leak", where, f"{label}：公开仓库禁止提交凭据类内容")


# --------------------------------------------------------------------------
# Schema 校验
# --------------------------------------------------------------------------
def load_validator(schema_path: Path):
    from jsonschema import Draft202012Validator, FormatChecker
    from jsonschema.validators import validator_for

    with schema_path.open("r", encoding="utf-8") as fh:
        schema = json.load(fh)
    cls = validator_for(schema, default=Draft202012Validator)
    cls.check_schema(schema)
    return cls(schema, format_checker=FormatChecker())


def schema_check(validator, payload: dict, report: Report, where: str) -> bool:
    ok = True
    for err in sorted(validator.iter_errors(payload), key=lambda e: list(e.absolute_path)):
        loc = "/".join(str(p) for p in err.absolute_path) or "<root>"
        report.error("schema", f"{where}#{loc}", err.message)
        ok = False
    return ok


# --------------------------------------------------------------------------
# 语义校验：任务
# --------------------------------------------------------------------------
def check_task(task: dict, where: str, report: Report) -> None:
    if task.get("record_class") == "synthetic" and not str(task.get("task_id", "")).startswith("synthetic-"):
        report.error(
            "synthetic-naming",
            where,
            "record_class 为 synthetic 的任务，task_id 必须以 'synthetic-' 开头，避免被误读为真实成果",
        )

    # 反向也拦：带 synthetic- 前缀的任务改成 actual / historical_report，
    # 等于把演练洗成真实记录。名字与类别必须同时改，改名字时人要显式决定。
    if str(task.get("task_id", "")).startswith("synthetic-") and task.get("record_class") != "synthetic":
        report.error(
            "synthetic-naming",
            where,
            f"task_id 以 'synthetic-' 开头，record_class 却是 {task.get('record_class')!r}；"
            "演练记录不得就地升级为真实记录，请另建任务并给出真实证据",
        )

    prov = task.get("provenance") or {}
    if task.get("record_class") == "actual" and prov.get("original_evidence_reviewed") is not True:
        report.error(
            "provenance",
            where,
            "record_class 为 actual 的任务必须 original_evidence_reviewed=true",
        )

    paths = task.get("paths") or {}
    for key in ("allowed", "frozen"):
        for item in paths.get(key, []):
            if not safe_rel_path(item):
                report.error("path-illegal", f"{where}#paths.{key}", f"非法路径：{item!r}")
    for item in paths.get("allowed", []):
        if under_any(item, paths.get("frozen", [])):
            report.warn(
                "path-overlap",
                f"{where}#paths",
                f"路径 {item!r} 同时出现在 allowed 与 frozen 中：允许把它作为授权例外，"
                "但每次改动仍需在 run 的 frozen_violations 里给出授权引用",
            )


# --------------------------------------------------------------------------
# 语义校验：单轮记录
# --------------------------------------------------------------------------
def check_tests(run: dict, where: str, report: Report) -> None:
    t = run.get("tests") or {}
    collected = t.get("collected")
    counts = {k: t.get(k) for k in ("passed", "failed", "skipped", "errors")}

    if collected is None:
        for k, v in counts.items():
            if v is not None:
                report.error(
                    "tests-unexecuted",
                    f"{where}#tests.{k}",
                    f"collected 为 null（未运行测试套件）时 {k} 必须为 null，不能用 0 伪装未执行",
                )
        return

    if any(v is None for v in counts.values()):
        report.error(
            "tests-incomplete",
            f"{where}#tests",
            "collected 非 null 时 passed/failed/skipped/errors 都必须给出整数",
        )
        return

    total = sum(counts.values())
    if total != collected:
        report.error(
            "tests-sum",
            f"{where}#tests",
            f"passed+failed+skipped+errors={total} 与 collected={collected} 不自洽",
        )


def check_correctness_claim(run: dict, where: str, report: Report) -> None:
    verdict = (run.get("verification") or {}).get("correctness")
    if verdict != "pass":
        return

    cmds = [c for c in run.get("commands", []) if c.get("role") == "correctness"]
    if not any(c.get("exit_code") == 0 for c in cmds):
        report.error(
            "claim-without-run",
            f"{where}#verification.correctness",
            "声明正确性通过，但没有任何 role=correctness 且 exit_code=0 的命令记录",
        )

    t = run.get("tests") or {}
    if t.get("collected") is None:
        report.error(
            "claim-without-tests",
            f"{where}#verification.correctness",
            "声明正确性通过，但 tests.collected 为 null（未运行测试套件）",
        )
        return
    if (t.get("failed") or 0) > 0 or (t.get("errors") or 0) > 0:
        report.error(
            "claim-contradicted",
            f"{where}#verification.correctness",
            f"声明正确性通过，但 failed={t.get('failed')} errors={t.get('errors')}",
        )
    if (t.get("passed") or 0) <= 0:
        report.error(
            "claim-empty-suite",
            f"{where}#verification.correctness",
            "声明正确性通过，但 passed=0",
        )


def check_measurement_claim(run: dict, where: str, report: Report) -> None:
    perf = run.get("performance") or {}
    has_value = perf.get("candidate_value") is not None
    has_speedup = perf.get("speedup") is not None

    if not (has_value or has_speedup):
        return

    bench = [c for c in run.get("commands", []) if c.get("role") == "benchmark"]
    if not any(c.get("exit_code") == 0 for c in bench):
        report.error(
            "measurement-without-command",
            f"{where}#performance",
            "存在性能数字，但没有 role=benchmark 且 exit_code=0 的命令记录",
        )

    usable = [
        e
        for e in run.get("evidence", [])
        if e.get("read") is True
        and e.get("available") is True
        and e.get("location_type") != "none"
    ]
    if not usable:
        report.error(
            "measurement-without-evidence",
            f"{where}#performance",
            "存在性能数字，但没有任何“已实际读到且可达”的证据条目",
        )


def check_performance_fields(run: dict, where: str, report: Report) -> None:
    perf = run.get("performance") or {}
    candidate = perf.get("candidate_value")

    if candidate is not None:
        if perf.get("metric_kind") == "latency" and perf.get("unit") not in LATENCY_UNITS:
            report.error(
                "unit",
                f"{where}#performance.unit",
                f"metric_kind=latency 时单位必须是 {sorted(LATENCY_UNITS)} 之一，实际 {perf.get('unit')!r}",
            )
        if perf.get("scope") in (None, "other") and not (perf.get("notes") or "").strip():
            report.error(
                "scope",
                f"{where}#performance.scope",
                "测量范围为 other 或缺失时必须写 notes 说明口径",
            )
        if perf.get("statistic") in (None, "none"):
            report.error(
                "statistic",
                f"{where}#performance.statistic",
                "存在性能数字时必须写明统计量",
            )
        if perf.get("warmup") is None:
            report.error(
                "warmup",
                f"{where}#performance.warmup",
                "存在性能数字时必须写明 warmup 次数",
            )
        if perf.get("samples") is None or (perf.get("samples") or 0) < 2:
            report.error(
                "samples",
                f"{where}#performance.samples",
                "存在性能数字时采样数必须 >=2，否则无法说明波动",
            )

    if perf.get("baseline_available") is False:
        for key in ("baseline_value", "speedup", "reduction_pct"):
            if perf.get(key) is not None:
                report.error(
                    "baseline-absent",
                    f"{where}#performance.{key}",
                    f"baseline_available=false 时 {key} 必须为 null，不能用无基线数据报加速比",
                )

    if perf.get("baseline_available") is True and candidate is not None:
        if perf.get("baseline_value") is None:
            report.error(
                "baseline-missing",
                f"{where}#performance.baseline_value",
                "baseline_available=true 但没有 baseline_value",
            )

    # 跨卡不能冒充同卡 A/B
    bd, cd = perf.get("baseline_device"), perf.get("candidate_device")
    if bd and cd and bd != cd:
        if perf.get("speedup") is not None or perf.get("reduction_pct") is not None:
            report.error(
                "cross-device-ab",
                f"{where}#performance",
                f"基线设备 {bd!r} 与候选设备 {cd!r} 不同，不得据此计算加速比或降幅",
            )


def check_arithmetic(run: dict, where: str, report: Report) -> None:
    perf = run.get("performance") or {}
    base, cand = perf.get("baseline_value"), perf.get("candidate_value")
    speedup, reduction = perf.get("speedup"), perf.get("reduction_pct")

    if base is None or cand is None:
        return
    if base <= 0 or cand <= 0:
        report.error("value-nonpositive", f"{where}#performance", "基线与候选值必须为正数")
        return

    minimize = perf.get("direction") == "minimize"

    if speedup is not None:
        expected = base / cand if minimize else cand / base
        if abs(speedup - expected) > max(REL_TOL * abs(expected), REL_TOL):
            report.error(
                "speedup-arithmetic",
                f"{where}#performance.speedup",
                f"speedup={speedup} 与重算值 {expected:.6f} 不符（direction={perf.get('direction')}）",
            )

    if reduction is not None:
        expected = (base - cand) / base * 100.0 if minimize else (cand - base) / base * 100.0
        if abs(reduction - expected) > PCT_TOL:
            report.error(
                "reduction-arithmetic",
                f"{where}#performance.reduction_pct",
                f"reduction_pct={reduction} 与重算值 {expected:.4f} 不符",
            )

    if speedup is not None and speedup < 1 and perf.get("verification", "accepted") == "accepted":
        report.warn(
            "speedup-below-1",
            f"{where}#performance",
            "加速比 < 1 却标记为性能验收通过，请确认这是有意的回退验收",
        )


def check_paths_and_frozen(run: dict, task: dict, where: str, report: Report) -> None:
    paths = task.get("paths") or {}
    frozen = paths.get("frozen", [])
    allowed = paths.get("allowed", [])
    impl = run.get("implementation_paths", [])

    violations = {
        str(v.get("path")): v for v in run.get("frozen_violations", []) if isinstance(v, dict)
    }

    for p in impl:
        if not safe_rel_path(p):
            report.error("path-illegal", f"{where}#implementation_paths", f"非法路径：{p!r}")
            continue
        if allowed and not under_any(p, allowed):
            report.error(
                "path-not-allowed",
                f"{where}#implementation_paths",
                f"路径 {p!r} 不在任务允许清单 {allowed} 内",
            )
        if under_any(p, frozen):
            v = violations.get(p)
            if v is None:
                report.error(
                    "frozen-unauthorized",
                    f"{where}#implementation_paths",
                    f"修改了冻结路径 {p!r} 但未在 frozen_violations 中声明授权",
                )
            elif v.get("authorized") is not True or not str(v.get("authorization_ref") or "").strip():
                report.error(
                    "frozen-unauthorized",
                    f"{where}#frozen_violations",
                    f"冻结路径 {p!r} 的授权不完整（authorized/authorization_ref）",
                )

    for p, v in violations.items():
        if not under_any(p, frozen):
            report.warn(
                "frozen-mismatch",
                f"{where}#frozen_violations",
                f"声明的冻结越界路径 {p!r} 并不在任务冻结清单内",
            )
        if v.get("authorized") is False:
            report.error(
                "frozen-violated",
                f"{where}#frozen_violations",
                f"冻结路径 {p!r} 被修改且未获授权，本轮结论无效",
            )


def check_evidence(run: dict, where: str, report: Report) -> None:
    seen: set[str] = set()
    for idx, ev in enumerate(run.get("evidence", [])):
        eid = ev.get("evidence_id")
        loc = f"{where}#evidence[{idx}]"

        if eid in seen:
            report.error("duplicate-evidence", loc, f"证据 ID 重复：{eid!r}")
        seen.add(eid)

        if ev.get("kind") == "absent" and ev.get("read") is True:
            report.error("absent-read", loc, "kind=absent（证据缺失）时 read 不能为 true")

        loc_type = ev.get("location_type")
        location = ev.get("location")

        if loc_type == "repo_artifact":
            if not safe_rel_path(str(location or "")):
                report.error("path-illegal", loc, f"仓库内证据路径非法：{location!r}")
                continue
            target = (REPO_ROOT / str(location)).resolve()
            if not str(target).startswith(str(REPO_ROOT)):
                report.error("path-escape", loc, f"证据路径逃逸出仓库：{location!r}")
                continue
            if target.is_file():
                if ev.get("available") is not True:
                    report.warn("evidence-flag", loc, "证据文件存在但 available=false")
                digest = ev.get("sha256")
                if digest and sha256_of(target) != digest:
                    report.error("evidence-hash", loc, "证据文件 sha256 与记录不符")
            else:
                if ev.get("available") is True:
                    report.error(
                        "evidence-missing",
                        loc,
                        f"声明 available=true 但仓库内找不到该证据：{location!r}",
                    )
        elif loc_type == "none":
            if ev.get("available") is True:
                report.error("evidence-missing", loc, "location_type=none 时 available 不能为 true")


def check_record_class(run: dict, task: dict, where: str, report: Report) -> None:
    rc = run.get("record_class")
    if rc != task.get("record_class"):
        report.error(
            "record-class-mismatch",
            f"{where}#record_class",
            f"run.record_class={rc!r} 与 task.record_class={task.get('record_class')!r} 不一致",
        )

    prov = run.get("provenance") or {}
    reviewed = prov.get("original_evidence_reviewed")
    verification = run.get("verification") or {}

    if rc == "actual":
        if reviewed is not True:
            report.error(
                "provenance",
                f"{where}#provenance",
                "record_class=actual 要求 original_evidence_reviewed=true",
            )
        if not any(c.get("exit_code") is not None for c in run.get("commands", [])):
            report.error(
                "actual-without-execution",
                f"{where}#commands",
                "record_class=actual 但没有任何带退出码的命令",
            )
        for ev in run.get("evidence", []):
            if ev.get("read") is True and ev.get("available") is False:
                report.error(
                    "actual-with-unavailable-evidence",
                    f"{where}#evidence",
                    f"actual 记录引用了不可达证据 {ev.get('evidence_id')!r}",
                )

    elif rc == "historical_report":
        transcripts = [
            e for e in run.get("evidence", []) if e.get("kind") == "report_transcript"
        ]
        if not transcripts:
            report.error(
                "historical-no-transcript",
                f"{where}#evidence",
                "historical_report 必须至少有一条 kind=report_transcript 的转述证据",
            )
        if reviewed is False and verification.get("performance") == "accepted":
            report.error(
                "historical-fake-acceptance",
                f"{where}#verification.performance",
                "原始证据未复核的历史转述不得标记性能验收通过",
            )
        if reviewed is False and run.get("decision", {}).get("outcome") == "keep":
            report.warn(
                "historical-keep",
                f"{where}#decision",
                "原始证据未复核却给出 keep 决策，请确认表述不会被认为本轮实测通过",
            )


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def collect(report: Report) -> tuple[dict[str, tuple[dict, str]], list[tuple[dict, str]]]:
    task_validator = load_validator(SCHEMAS_DIR / "task.schema.json")
    run_validator = load_validator(SCHEMAS_DIR / "run.schema.json")

    tasks: dict[str, tuple[dict, str]] = {}
    if not TASKS_DIR.is_dir():
        report.error("layout", "tasks/", "缺少 tasks/ 目录")
        return tasks, []

    for task_file in sorted(TASKS_DIR.glob("*/task.json")):
        where = f"tasks/{task_file.parent.name}/task.json"
        raw = task_file.read_text(encoding="utf-8", errors="replace")
        scan_secrets(raw, report, where)
        data = load_json(task_file, report, where)
        if data is None:
            continue
        report.task_count += 1
        schema_check(task_validator, data, report, where)
        tid = data.get("task_id")
        if tid != task_file.parent.name:
            report.error(
                "task-id-mismatch",
                where,
                f"task_id={tid!r} 与目录名 {task_file.parent.name!r} 不一致",
            )
        if tid in tasks:
            report.error("duplicate-id", where, f"task_id 重复：{tid!r}")
        else:
            tasks[tid] = (data, where)
        check_task(data, where, report)

    stray = [p for p in TASKS_DIR.iterdir() if p.is_dir() and not (p / "task.json").is_file()]
    for p in sorted(stray):
        report.error("layout", f"tasks/{p.name}", "任务目录缺少 task.json")

    runs: list[tuple[dict, str]] = []
    if not RUNS_DIR.is_dir():
        report.warn("layout", "experiments/", "缺少 experiments/ 目录（尚无实验记录）")
        return tasks, runs

    seen_run_ids: set[str] = set()
    seen_rounds: set[tuple[str, int]] = set()

    for run_file in sorted(RUNS_DIR.glob("*/*.json")):
        where = f"experiments/{run_file.parent.name}/{run_file.name}"
        raw = run_file.read_text(encoding="utf-8", errors="replace")
        scan_secrets(raw, report, where)
        data = load_json(run_file, report, where)
        if data is None:
            continue
        report.run_count += 1
        schema_check(run_validator, data, report, where)

        rid = data.get("run_id")
        if rid != run_file.stem:
            report.error(
                "run-id-mismatch",
                where,
                f"run_id={rid!r} 与文件名 {run_file.stem!r} 不一致",
            )
        if rid in seen_run_ids:
            report.error("duplicate-id", where, f"run_id 重复：{rid!r}")
        seen_run_ids.add(rid)

        tid = data.get("task_id")
        if data.get("task_id") != run_file.parent.name:
            report.error(
                "run-task-dir",
                where,
                f"task_id={tid!r} 与所在目录 {run_file.parent.name!r} 不一致",
            )

        rnd = data.get("round")
        key = (str(tid), rnd) if isinstance(rnd, int) else None
        if key is not None:
            if key in seen_rounds:
                report.error("duplicate-round", where, f"{tid} 的 round={rnd} 重复")
            seen_rounds.add(key)

        runs.append((data, where))

        if tid not in tasks:
            report.error("task-ref", f"{where}#task_id", f"引用了不存在的任务 {tid!r}")
            continue

        task = tasks[tid][0]
        check_tests(data, where, report)
        check_correctness_claim(data, where, report)
        check_measurement_claim(data, where, report)
        check_performance_fields(data, where, report)
        check_arithmetic(data, where, report)
        check_paths_and_frozen(data, task, where, report)
        check_evidence(data, where, report)
        check_record_class(data, task, where, report)

    stray_runs = [p for p in RUNS_DIR.iterdir() if p.is_dir() and p.name not in tasks]
    for p in sorted(stray_runs):
        report.error(
            "layout",
            f"experiments/{p.name}",
            "实验目录没有对应的任务记录（tasks/<task_id>/task.json）",
        )

    return tasks, runs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 kernel-lab 记录")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    report = Report()
    try:
        collect(report)
    except ImportError as exc:
        print(f"缺少依赖：{exc}. 请先 pip install -r requirements.txt", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                {
                    "tasks": report.task_count,
                    "runs": report.run_count,
                    "errors": len(report.errors),
                    "warnings": len(report.warnings),
                    "issues": [
                        {
                            "level": i.level,
                            "code": i.code,
                            "where": i.where,
                            "message": i.message,
                        }
                        for i in report.issues
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print("kernel-lab 记录校验")
        print(f"  任务记录 {report.task_count} 条，实验记录 {report.run_count} 条")
        print("")
        for issue in report.issues:
            print("  " + issue.render())
        if report.issues:
            print("")
        print(f"结果：{len(report.errors)} error, {len(report.warnings)} warning")

    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
