"""validate_records.py 的离线测试。

每个用例都在临时仓库里跑真实脚本，断言**错误码**出现/不出现，
不依赖日志文案，也不接触任何设备。
"""

from __future__ import annotations

import unittest

from _fixtures import Sandbox, clone, load_records, run_repo_validator

SYNTH_TASK = "synthetic-toy-add"
SYNTH_RUN = ("synthetic-toy-add", "R-synthetic-toy-add-001")
HIST_RUN = ("iluvatar-gather-sampler-output", "R-iluvatar-gso-001")


def sandbox_with(mutator=None) -> Sandbox:
    records = clone(load_records())
    if mutator is not None:
        mutator(records[0], records[1])
    return Sandbox(records)


class BaseCase(unittest.TestCase):
    def assertHasCode(self, out: str, code: str) -> None:
        self.assertIn(f"({code})", out, f"期望出现错误码 {code}，实际输出：\n{out}")

    def assertLacksCode(self, out: str, code: str) -> None:
        self.assertNotIn(f"({code})", out, f"不应出现错误码 {code}，实际输出：\n{out}")


class TestHappyPath(BaseCase):
    def test_repository_records_are_valid(self) -> None:
        """仓库里已提交的记录必须通过校验（合法记录基线）。"""
        rc, out = run_repo_validator()
        self.assertEqual(rc, 0, out)
        self.assertIn("0 error", out)


class TestSchemaAndIdentity(BaseCase):
    def test_missing_required_field(self) -> None:
        def mutate(tasks, runs):
            del runs[SYNTH_RUN]["hypothesis"]

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "schema")
        self.assertIn("hypothesis", out)

    def test_unknown_task_reference(self) -> None:
        def mutate(tasks, runs):
            runs[("ghost-task", "R-ghost-001")] = dict(
                runs[SYNTH_RUN],
                run_id="R-ghost-001",
                task_id="ghost-task",
                round=1,
            )

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "task-ref")

    def test_duplicate_run_id(self) -> None:
        def mutate(tasks, runs):
            dup = dict(runs[SYNTH_RUN], round=2)
            runs[(SYNTH_TASK, "R-iluvatar-gso-001")] = dup

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "duplicate-id")

    def test_duplicate_round(self) -> None:
        def mutate(tasks, runs):
            dup = dict(runs[SYNTH_RUN], run_id="R-synthetic-toy-add-002")
            runs[(SYNTH_TASK, "R-synthetic-toy-add-002")] = dup

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "duplicate-round")

    def test_record_class_mismatch(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["record_class"] = "actual"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "record-class-mismatch")


class TestCountsAndClaims(BaseCase):
    def test_test_count_not_self_consistent(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["tests"]["passed"] = 5  # 4+0+0+0 != 4

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "tests-sum")

    def test_zero_padded_unexecuted_tests(self) -> None:
        def mutate(tasks, runs):
            runs[HIST_RUN]["tests"]["failed"] = 0

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "tests-unexecuted")

    def test_fake_pass_without_any_command(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["commands"] = []

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "claim-without-run")

    def test_fake_pass_with_failed_tests(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["tests"].update(passed=3, failed=1)

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "claim-contradicted")

    def test_fake_pass_with_null_suite(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["tests"] = {
                "collected": None,
                "passed": None,
                "failed": None,
                "skipped": None,
                "errors": None,
            }

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "claim-without-tests")


class TestPerformance(BaseCase):
    def test_speedup_without_baseline(self) -> None:
        def mutate(tasks, runs):
            perf = runs[SYNTH_RUN]["performance"]
            perf.update(baseline_available=False, baseline_value=None, reduction_pct=None)

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "baseline-absent")

    def test_wrong_speedup_arithmetic(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["performance"]["speedup"] = 1.5

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "speedup-arithmetic")

    def test_wrong_reduction_arithmetic(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["performance"]["reduction_pct"] = 5.0

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "reduction-arithmetic")

    def test_cross_device_ab(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["performance"]["candidate_device"] = "H100"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "cross-device-ab")

    def test_latency_unit_must_be_time(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["performance"]["unit"] = "GB/s"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "unit")

    def test_missing_samples(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["performance"]["samples"] = None

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "samples")

    def test_measurement_without_evidence(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["evidence"][0]["available"] = False

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "measurement-without-evidence")


class TestPathsAndFrozen(BaseCase):
    def test_frozen_path_without_authorization(self) -> None:
        def mutate(tasks, runs):
            tasks[SYNTH_TASK]["paths"]["allowed"].append("tests/test_toy.py")
            runs[SYNTH_RUN]["implementation_paths"] = ["tests/test_toy.py"]

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "frozen-unauthorized")

    def test_frozen_path_with_authorization_passes(self) -> None:
        def mutate(tasks, runs):
            tasks[SYNTH_TASK]["paths"]["allowed"].append("tests/test_toy.py")
            runs[SYNTH_RUN]["implementation_paths"] = ["tests/test_toy.py"]
            runs[SYNTH_RUN]["frozen_violations"] = [
                {
                    "path": "tests/test_toy.py",
                    "authorized": True,
                    "authorization_ref": "task-note: 本轮允许新增回归用例",
                }
            ]

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 0, out)

    def test_absolute_path_is_rejected(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["implementation_paths"] = ["/etc/passwd"]

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "path-illegal")

    def test_path_outside_allowlist(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["implementation_paths"] = ["elsewhere/kernel.py"]

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "path-not-allowed")

    def test_parent_traversal_is_rejected(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["implementation_paths"] = ["../outside.py"]

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "path-illegal")


class TestEvidenceAndClasses(BaseCase):
    def test_evidence_hash_mismatch(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["evidence"][0]["sha256"] = "a" * 64

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "evidence-hash")

    def test_historical_without_transcript(self) -> None:
        def mutate(tasks, runs):
            for ev in runs[HIST_RUN]["evidence"]:
                ev["kind"] = "raw_log"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "historical-no-transcript")

    def test_historical_cannot_claim_performance_acceptance(self) -> None:
        def mutate(tasks, runs):
            runs[HIST_RUN]["verification"]["performance"] = "accepted"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "historical-fake-acceptance")

    def test_actual_without_any_execution(self) -> None:
        def mutate(tasks, runs):
            tasks[SYNTH_TASK]["record_class"] = "actual"
            runs[SYNTH_RUN]["record_class"] = "actual"
            runs[SYNTH_RUN]["commands"] = []

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "actual-without-execution")

    def test_synthetic_task_needs_prefix(self) -> None:
        """合成任务改名成普通名字时，必须被拦下，避免被读成真实成果。"""
        records = clone(load_records())
        task = records[0].pop(SYNTH_TASK)
        task["task_id"] = "toy-add"
        records[0]["toy-add"] = task

        run = records[1].pop(SYNTH_RUN)
        run["task_id"] = "toy-add"
        records[1][("toy-add", "R-synthetic-toy-add-001")] = run

        with Sandbox(records) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "synthetic-naming")


class TestSafety(BaseCase):
    def test_secret_looking_content_is_rejected(self) -> None:
        def mutate(tasks, runs):
            runs[SYNTH_RUN]["hypothesis"] += " password=hunter2secret"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "secret-leak")

    def test_validator_never_executes_recorded_commands(self) -> None:
        """记录里的命令只是文本：校验器不得创建文件、不得执行任何东西。"""

        def mutate(tasks, runs):
            runs[SYNTH_RUN]["commands"] = [
                {
                    "role": "other",
                    "argv_text": "echo pwned > pwned.txt",
                    "exit_code": None,
                },
                {
                    "role": "other",
                    "argv_text": "touch pwned2.txt",
                    "exit_code": None,
                },
            ]

        with sandbox_with(mutate) as sb:
            sb.validate()
            root = sb.root
            assert root is not None
            self.assertFalse((root / "pwned.txt").exists(), "校验器执行了记录中的命令")
            self.assertFalse((root / "pwned2.txt").exists(), "校验器执行了记录中的命令")


DRILL_TASK = "synthetic-kda-contract-drill"
DRILL_RUN = (DRILL_TASK, "R-synthetic-kda-contract-drill-001")


class TestWorkflowDrillKind(BaseCase):
    """kind=workflow_drill 是第二阶段新增的第三类工作类型。

    它只表示"本轮演练执行器/工具链，不是算子适配或优化"，
    因此必须：schema 接受它、不因它放宽任何门禁、索引里仍算 synthetic。
    """

    def test_drill_records_pass_validation(self) -> None:
        records = clone(load_records())
        self.assertEqual(records[0][DRILL_TASK]["kind"], "workflow_drill")
        with Sandbox(records) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 0, out)
        self.assertIn("0 error", out)

    def test_unknown_kind_is_rejected(self) -> None:
        def mutate(tasks, runs):
            tasks[DRILL_TASK]["kind"] = "benchmark_demo"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "schema")
        self.assertIn("kind", out)

    def test_drill_kind_does_not_relax_performance_gate(self) -> None:
        """换 kind 不能变成"可以报没有证据的性能数字"。"""

        def mutate(tasks, runs):
            run = runs[DRILL_RUN]
            run["performance"].update(
                {
                    "metric": "latency",
                    "metric_kind": "latency",
                    "unit": "ms",
                    "scope": "kernel_only",
                    "statistic": "median",
                    "warmup": 5,
                    "samples": 20,
                    "candidate_value": 0.98,
                }
            )

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "measurement-without-command")

    def test_drill_kind_does_not_reclassify_as_actual(self) -> None:
        """把 kind 改掉不能把 synthetic 洗成 actual。"""

        def mutate(tasks, runs):
            tasks[DRILL_TASK]["record_class"] = "actual"
            runs[DRILL_RUN]["record_class"] = "actual"

        with sandbox_with(mutate) as sb:
            rc, out = sb.validate()
        self.assertEqual(rc, 1)
        self.assertHasCode(out, "synthetic-naming")


if __name__ == "__main__":
    unittest.main()
