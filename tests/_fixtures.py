"""测试夹具：把仓库的 scripts/ + schemas/ + evidence/ 复制到临时目录，
再把给定的 task/run 记录写进去，使被测脚本在隔离环境里运行。

这样做的原因：scripts/*.py 用 ``__file__`` 推导仓库根，不能靠参数切换数据目录。
复制一份最小骨架比在生产目录里改数据安全得多。
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable


def load_records() -> tuple[dict[str, dict], dict[tuple[str, str], dict]]:
    """读取仓库里当前的真实记录，作为合法基线。"""
    tasks: dict[str, dict] = {}
    for path in sorted((REPO / "tasks").glob("*/task.json")):
        tasks[path.parent.name] = json.loads(path.read_text(encoding="utf-8"))

    runs: dict[tuple[str, str], dict] = {}
    for path in sorted((REPO / "experiments").glob("*/*.json")):
        runs[(path.parent.name, path.stem)] = json.loads(path.read_text(encoding="utf-8"))
    return tasks, runs


def clone(records: tuple[dict, dict]) -> tuple[dict, dict]:
    tasks, runs = records
    return copy.deepcopy(tasks), copy.deepcopy(runs)


def write_repo(root: Path, tasks: dict[str, dict], runs: dict[tuple[str, str], dict]) -> Path:
    for sub in ("scripts", "schemas"):
        shutil.copytree(REPO / sub, root / sub)
    if (REPO / "evidence").is_dir():
        shutil.copytree(REPO / "evidence", root / "evidence")

    (root / "tasks").mkdir(exist_ok=True)
    for tid, data in tasks.items():
        d = root / "tasks" / tid
        d.mkdir(parents=True, exist_ok=True)
        (d / "task.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    (root / "experiments").mkdir(exist_ok=True)
    for (tid, rid), data in runs.items():
        d = root / "experiments" / tid
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{rid}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    return root


class Sandbox:
    """上下文管理器：临时仓库 + 运行被测脚本。"""

    def __init__(self, records: tuple[dict, dict] | None = None) -> None:
        self.records = records or load_records()
        self._tmp: tempfile.TemporaryDirectory | None = None
        self.root: Path | None = None

    def __enter__(self) -> "Sandbox":
        self._tmp = tempfile.TemporaryDirectory(prefix="kernellab-test-")
        self.root = write_repo(Path(self._tmp.name), *self.records)
        return self

    def __exit__(self, *exc: Any) -> None:
        if self._tmp is not None:
            self._tmp.cleanup()

    # -- 运行 ---------------------------------------------------------------
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        assert self.root is not None
        return subprocess.run(
            [PY, *args],
            cwd=str(self.root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def validate(self) -> tuple[int, str]:
        proc = self._run(str(self.root / "scripts" / "validate_records.py"))
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def build_index(self, *extra: str) -> tuple[int, str]:
        proc = self._run(str(self.root / "scripts" / "build_index.py"), *extra)
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    # -- 便捷访问 -----------------------------------------------------------
    @property
    def tasks(self) -> dict[str, dict]:
        return self.records[0]

    @property
    def runs(self) -> dict[tuple[str, str], dict]:
        return self.records[1]

    def first_run(self) -> dict:
        return next(iter(self.runs.values()))


def run_repo_validator() -> tuple[int, str]:
    """直接对仓库本身跑一次校验（不复制）。"""
    proc = subprocess.run(
        [PY, str(REPO / "scripts" / "validate_records.py")],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
