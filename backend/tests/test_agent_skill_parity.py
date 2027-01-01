from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANONICAL = ROOT / ".agent" / "skills"
CLAUDE = ROOT / ".claude" / "skills"
FULL_COPIES = {"karpathy-guidelines"}


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        raise AssertionError(f"{path} thiếu frontmatter")
    fields = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(": ")
        if sep and not line.startswith(" "):
            fields[key] = value
    return fields


class AgentSkillParityTests(unittest.TestCase):
    def test_every_canonical_skill_has_claude_discovery(self) -> None:
        canonical = sorted(p.name for p in CANONICAL.iterdir() if (p / "SKILL.md").is_file())
        claude = sorted(p.name for p in CLAUDE.iterdir() if (p / "SKILL.md").is_file())
        self.assertEqual(canonical, claude)

    def test_name_and_description_match_canonical(self) -> None:
        for skill_dir in CANONICAL.iterdir():
            source = skill_dir / "SKILL.md"
            if not source.is_file():
                continue
            with self.subTest(skill=skill_dir.name):
                expected = frontmatter(source)
                actual = frontmatter(CLAUDE / skill_dir.name / "SKILL.md")
                self.assertEqual(actual["name"], skill_dir.name)
                self.assertEqual(actual["name"], expected["name"])
                self.assertEqual(actual["description"], expected["description"])

    def test_pointer_skills_reference_existing_canonical_file(self) -> None:
        for skill_dir in CLAUDE.iterdir():
            if skill_dir.name in FULL_COPIES or not (skill_dir / "SKILL.md").is_file():
                continue
            with self.subTest(skill=skill_dir.name):
                text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
                link = f"../../../.agent/skills/{skill_dir.name}/SKILL.md"
                self.assertIn(link, text)
                self.assertTrue((skill_dir / link).resolve().is_file())


if __name__ == "__main__":
    unittest.main()
