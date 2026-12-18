"""Unit tests for tools/build_dist.py validation, privacy gate, and release packaging."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import build_dist as bd  # noqa: E402


class TestSkillValidation(unittest.TestCase):
    def test_all_repo_skills_and_plugin_and_privacy_gate_pass(self) -> None:
        skill_dirs = bd.discover_skill_dirs(REPO_ROOT / "skills")
        self.assertEqual(
            [d.name for d in skill_dirs],
            ["clean-engineering", "clear-writing", "session-hygiene"],
        )
        for skill_dir in skill_dirs:
            res = bd.validate_skill(skill_dir)
            self.assertTrue(res.ok, msg=f"{skill_dir.name} errors: {res.errors}")

        ag_res = bd.validate_antigravity_plugin(REPO_ROOT / "packaging" / "antigravity")
        self.assertTrue(ag_res.ok, msg=f"Plugin errors: {ag_res.errors}")

        leak_res = bd.scan_for_leaks(REPO_ROOT)
        self.assertTrue(leak_res.ok, msg=f"Privacy gate errors: {leak_res.errors}")

    def test_rejects_reserved_name_and_folder_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "my-skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                "---\nname: claude-helper\ndescription: Helps with stuff.\n---\n\n# Hi\n",
                encoding="utf-8",
            )
            res = bd.validate_skill(skill_dir)
            self.assertFalse(res.ok)
            joined = " ".join(res.errors)
            self.assertIn("reserved word", joined)
            self.assertIn("match parent folder", joined)

    def test_rejects_broken_and_escaping_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = Path(tmp) / "clean-skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                "---\nname: clean-skill\ndescription: Valid description.\n---\n\n"
                "See [missing](./references/nope.md) and [escape](../../etc/passwd).\n",
                encoding="utf-8",
            )
            res = bd.validate_skill(skill_dir)
            self.assertFalse(res.ok)
            joined = " ".join(res.errors)
            self.assertIn("Broken link", joined)
            self.assertIn("escapes skill directory", joined)

    def test_rejects_unknown_antigravity_plugin_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp)
            (plugin_dir / "plugin.json").write_text(
                json.dumps(
                    {
                        "name": "valid-plugin",
                        "description": "Valid description.",
                        "bogusField": True,
                    }
                ),
                encoding="utf-8",
            )
            res = bd.validate_antigravity_plugin(plugin_dir)
            self.assertFalse(res.ok)
            self.assertIn("Unknown top-level fields", " ".join(res.errors))

    def test_validates_antigravity_plugin_author_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp)
            (plugin_dir / "plugin.json").write_text(
                json.dumps(
                    {
                        "name": "valid-plugin",
                        "description": "Valid description.",
                        "author": {"name": "", "url": "http://insecure.example.com", "extra": 1},
                    }
                ),
                encoding="utf-8",
            )
            res = bd.validate_antigravity_plugin(plugin_dir)
            self.assertFalse(res.ok)
            joined = " ".join(res.errors)
            self.assertIn("author.name", joined)
            self.assertIn("author.url", joined)
            self.assertIn("Unknown fields in plugin.json 'author'", joined)

    def test_privacy_gate_catches_local_paths_private_ips_and_extensionless_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.md").write_text(
                "Do not leak /Users/alice/secret or 192.168.0.1 or 100.64.0.1.\n",
                encoding="utf-8",
            )
            (root / "LICENSE").write_text(
                "Contact owner@private-domain.org for details.\n",
                encoding="utf-8",
            )
            res = bd.scan_for_leaks(root)
            self.assertFalse(res.ok)
            joined = " ".join(res.errors)
            self.assertIn("local_unix_user_path", joined)
            self.assertIn("private_lan_ip", joined)
            self.assertIn("tailscale_cgnat_ip", joined)
            self.assertIn("LICENSE:1", joined)


class TestDistributionBuild(unittest.TestCase):
    def test_builds_all_skill_zips_antigravity_suite_and_checksums(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist_dir = Path(tmp) / "dist"
            outputs = bd.build_distributions(REPO_ROOT, dist_dir)

            for skill_name in ("session-hygiene", "clear-writing", "clean-engineering"):
                skill_zip = Path(outputs[f"{skill_name}_skill_zip"])
                self.assertTrue(skill_zip.is_file())
                with zipfile.ZipFile(skill_zip, "r") as zf:
                    names = set(zf.namelist())
                    self.assertIn(f"{skill_name}/SKILL.md", names)
                    self.assertFalse(
                        any("__pycache__" in n or ".DS_Store" in n for n in names)
                    )

            ag_dir = Path(outputs["antigravity_plugin_dir"])
            self.assertTrue((ag_dir / "plugin.json").is_file())
            self.assertTrue((ag_dir / "assets" / "logo.svg").is_file())
            for skill_name in ("session-hygiene", "clear-writing", "clean-engineering"):
                self.assertTrue((ag_dir / "skills" / skill_name / "SKILL.md").is_file())

            checksums = Path(outputs["checksums"]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(checksums), 4)

    def test_builds_are_byte_deterministic_across_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dist_a = Path(tmp) / "dist-a"
            dist_b = Path(tmp) / "dist-b"
            out_a = bd.build_distributions(REPO_ROOT, dist_a)
            out_b = bd.build_distributions(REPO_ROOT, dist_b)
            self.assertEqual(
                Path(out_a["checksums"]).read_text(encoding="utf-8"),
                Path(out_b["checksums"]).read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
