"""build_index.py 的离线测试：确定性、合成隔离、多后端视图、陈旧检测。"""

from __future__ import annotations

import json
import unittest

from _fixtures import Sandbox, clone, load_records


class TestIndexGeneration(unittest.TestCase):
    def test_generate_then_check_passes(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            rc, out = sb.build_index()
            self.assertEqual(rc, 0, out)
            rc2, out2 = sb.build_index("--check")
            self.assertEqual(rc2, 0, out2)

    def test_output_is_byte_stable(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            root = sb.root
            assert root is not None
            sb.build_index("--quiet")
            first_md = (root / "reports" / "INDEX.md").read_bytes()
            first_json = (root / "reports" / "index.json").read_bytes()
            sb.build_index("--quiet")
            self.assertEqual(first_md, (root / "reports" / "INDEX.md").read_bytes())
            self.assertEqual(first_json, (root / "reports" / "index.json").read_bytes())

    def test_stale_index_is_detected(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            root = sb.root
            assert root is not None
            sb.build_index("--quiet")
            # 改记录但不重建索引
            target = root / "tasks" / "synthetic-toy-add" / "task.json"
            data = json.loads(target.read_text(encoding="utf-8"))
            data["next_step"] = "索引应该过期了"
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

            rc, out = sb.build_index("--check")
            self.assertEqual(rc, 1, out)
            self.assertIn("不一致", out)

    def test_missing_index_is_detected(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            rc, out = sb.build_index("--check")
            self.assertEqual(rc, 1)
            self.assertIn("缺少", out)


class TestSyntheticIsolation(unittest.TestCase):
    def test_synthetic_not_counted_as_real(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            root = sb.root
            assert root is not None
            sb.build_index("--quiet")
            index = json.loads((root / "reports" / "index.json").read_text(encoding="utf-8"))

            stats = index["stats"]
            self.assertGreaterEqual(stats["tasks_synthetic"], 1)
            self.assertEqual(stats["tasks_total"], stats["tasks_real"] + stats["tasks_synthetic"])

            for row in index["tasks"]:
                if row["record_class"] == "synthetic":
                    self.assertTrue(row["task_id"].startswith("synthetic-"))

            real_ids = {
                row["task_id"] for row in index["tasks"] if row["record_class"] != "synthetic"
            }
            self.assertNotIn("synthetic-toy-add", real_ids)

    def test_markdown_separates_synthetic_section(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            root = sb.root
            assert root is not None
            sb.build_index("--quiet")
            md = (root / "reports" / "INDEX.md").read_text(encoding="utf-8")

            self.assertIn("## 合成示例（不计入成果）", md)
            synthetic_section = md.split("## 合成示例（不计入成果）", 1)[1]
            self.assertIn("synthetic-toy-add", synthetic_section)
            # 真实任务表里不应出现合成任务
            overview = md.split("## 任务总览", 1)[1].split("## 同一算子的多后端视图", 1)[0]
            self.assertNotIn("synthetic-toy-add", overview)


class TestMultiBackend(unittest.TestCase):
    def test_same_operator_two_backends_are_grouped(self) -> None:
        records = clone(load_records())
        tasks, runs = records
        twin = json.loads(json.dumps(tasks["s60-gla-historical"]))
        twin["task_id"] = "s60-gla-historical-h100"
        twin["target"] = dict(twin["target"], backend="cuda", device="H800")
        twin["status"] = "planned"
        tasks["s60-gla-historical-h100"] = twin

        with Sandbox(records) as sb:
            root = sb.root
            assert root is not None
            sb.build_index("--quiet")
            md = (root / "reports" / "INDEX.md").read_text(encoding="utf-8")

            section = md.split("## 同一算子的多后端视图", 1)[1].split("##", 1)[0]
            self.assertIn("enflame-gcu", section)
            self.assertIn("cuda", section)
            self.assertIn("s60-gla-historical-h100", section)

            index = json.loads((root / "reports" / "index.json").read_text(encoding="utf-8"))
            self.assertIn("gla-chunked-forward", index["operators"])
            self.assertEqual(len(index["operators"]["gla-chunked-forward"]), 2)


class TestEvidenceIndex(unittest.TestCase):
    def test_evidence_entries_are_listed_with_reachability(self) -> None:
        with Sandbox(clone(load_records())) as sb:
            root = sb.root
            assert root is not None
            sb.build_index("--quiet")
            md = (root / "reports" / "INDEX.md").read_text(encoding="utf-8")

            self.assertIn("## 证据入口", md)
            self.assertIn("ev-iluvatar-gso-accuracy", md)
            self.assertIn("absent", md)
            self.assertIn("## 阻塞与停止", md)


if __name__ == "__main__":
    unittest.main()
