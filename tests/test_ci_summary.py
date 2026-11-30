"""ci_summary.py 的离线测试：只读、可解析、失败不外抛。"""

from __future__ import annotations

import subprocess
import sys
import unittest

from _fixtures import REPO, PY


class TestCiSummary(unittest.TestCase):
    def test_emits_markdown_with_stats(self) -> None:
        proc = subprocess.run(
            [PY, str(REPO / "scripts" / "ci_summary.py")],
            cwd=str(REPO),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertIn("## 实验记录与工具校验", out)
        self.assertIn("任务记录", out)
        self.assertIn("代表任何硬件验收", out)

    def test_does_not_write_any_file(self) -> None:
        before = {p.as_posix() for p in REPO.rglob("*") if p.is_file()}
        subprocess.run(
            [PY, str(REPO / "scripts" / "ci_summary.py")],
            cwd=str(REPO),
            capture_output=True,
            text=True,
        )
        after = {p.as_posix() for p in REPO.rglob("*") if p.is_file()}
        self.assertEqual(before, after, "ci_summary.py 不应写文件")


if __name__ == "__main__":
    unittest.main()
