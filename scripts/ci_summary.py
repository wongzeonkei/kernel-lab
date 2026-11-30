#!/usr/bin/env python3
"""生成 GitHub Actions Summary（Markdown 到 stdout）。

只读记录与 `validate_records.py --json` 的输出，不执行任何命令、不写文件。
CI 用它把"记录统计 + 校验问题"写进 $GITHUB_STEP_SUMMARY。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    script = REPO_ROOT / "scripts" / "validate_records.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    print("## 实验记录与工具校验")
    print()
    print("- 记录校验：`python scripts/validate_records.py`")
    print("- 索引检查：`python scripts/build_index.py --check`")
    print("- 离线单测：`python -m unittest discover -s tests`")
    print()

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        print("校验输出无法解析，请查看上一步日志。")
        return 0

    print("### 记录统计")
    print()
    print(f"- 任务记录：{data['tasks']} 条")
    print(f"- 实验记录：{data['runs']} 条")
    print(f"- error：{data['errors']}，warning：{data['warnings']}")
    print()

    if data["issues"]:
        print("### 问题")
        print()
        for issue in data["issues"][:20]:
            print(f"- `{issue['level']}` **{issue['code']}** @ `{issue['where']}`：{issue['message']}")
        if len(data["issues"]) > 20:
            print(f"- ……共 {len(data['issues'])} 条，仅显示前 20 条")
        print()

    print("> 绿色仅代表记录与工具检查通过，**不**代表任何硬件验收。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
