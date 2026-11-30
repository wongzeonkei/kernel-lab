"""技能与项目级配置的静态校验。

这些测试只覆盖**能自动判定**的部分：
①文件格式有效、②项目配置把 skills/ 暴露出去。
③正文被 agent 加载、④技能被用于完成任务，本质上无法在这里自动判定，
不要为它们编造"通过"的断言。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO / "skills"
EXPECTED = {"lab-plan", "lab-debug", "lab-verify"}


def parse_frontmatter(text: str) -> dict[str, str]:
    """只解析顶部的 key: value 行，够用即可，不引入 YAML 依赖。"""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end].strip("\n")
    out: dict[str, str] = {}
    for line in block.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip()
    return out


class TestSkillFiles(unittest.TestCase):
    def test_expected_skills_exist(self) -> None:
        found = {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()}
        self.assertTrue(
            EXPECTED.issubset(found),
            f"缺少技能目录：{sorted(EXPECTED - found)}；实际：{sorted(found)}",
        )

    def test_each_skill_has_frontmatter_named_after_directory(self) -> None:
        for name in sorted(EXPECTED):
            path = SKILLS_DIR / name / "SKILL.md"
            self.assertTrue(path.is_file(), f"缺少 {path}")
            meta = parse_frontmatter(path.read_text(encoding="utf-8"))
            self.assertEqual(
                meta.get("name"), name, f"{path} 的 name 必须与目录名一致"
            )
            self.assertGreaterEqual(
                len(meta.get("description", "")), 20, f"{path} 的 description 过短"
            )

    def test_skill_filenames_are_exactly_skill_md(self) -> None:
        # 大小写敏感：SKILL.md 写成 skill.md 时某些 CLI 不再识别
        for name in sorted(EXPECTED):
            entries = {p.name for p in (SKILLS_DIR / name).iterdir()}
            self.assertIn("SKILL.md", entries, f"{name} 目录下没有精确命名的 SKILL.md")


class TestOpencodeProjectConfig(unittest.TestCase):
    def setUp(self) -> None:
        self.path = REPO / "opencode.json"
        self.assertTrue(self.path.is_file(), "缺少项目级 opencode.json")
        self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def test_config_is_valid_json_with_schema_pointer(self) -> None:
        self.assertEqual(self.data.get("$schema"), "https://opencode.ai/config.json")

    def test_skills_is_a_list_of_existing_directories(self) -> None:
        skills = self.data.get("skills")
        self.assertIsInstance(skills, list, "skills 必须是数组（对象形式在 v2 已废弃）")
        self.assertTrue(skills, "skills 不能为空")
        for entry in skills:
            self.assertIsInstance(entry, str)
            resolved = (REPO / entry).resolve()
            self.assertTrue(resolved.is_dir(), f"skills 路径不存在：{entry}")
            self.assertEqual(
                resolved,
                SKILLS_DIR.resolve(),
                f"{entry} 必须指向仓库内唯一的 skills/，不要复制第二份正文",
            )

    def test_config_does_not_duplicate_skill_bodies(self) -> None:
        """配置只引用路径；仓库里不应出现第二份 SKILL.md。"""
        bodies = [
            p
            for p in REPO.rglob("SKILL.md")
            if ".git" not in p.parts and "node_modules" not in p.parts
        ]
        self.assertEqual(
            len(bodies), len(EXPECTED), f"SKILL.md 出现 {len(bodies)} 份，应为 {len(EXPECTED)} 份"
        )


if __name__ == "__main__":
    unittest.main()
