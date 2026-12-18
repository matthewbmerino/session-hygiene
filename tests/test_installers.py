"""Unit tests for install.sh platform overrides, selective installs, and error handling."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL_SH = REPO_ROOT / "install.sh"
ALL_SKILLS = ("session-hygiene", "clear-writing", "clean-engineering")
BASH_AVAILABLE = os.name != "nt" and shutil.which("bash") is not None


def setUpModule() -> None:
    if not BASH_AVAILABLE:
        raise unittest.SkipTest("install.sh tests require a POSIX environment with bash")


def run_installer(
    *args: str,
    env_overrides: dict[str, str | None] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run install.sh in an isolated environment without touching real user config."""
    env = os.environ.copy()
    for var in ("HERMES_HOME", "ANTIGRAVITY_CONFIG_DIR", "CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        env.pop(var, None)
    if env_overrides:
        for key, value in env_overrides.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
    return subprocess.run(
        ["bash", str(INSTALL_SH), *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


class TestInstallerOverrides(unittest.TestCase):
    def test_hermes_home_override_installs_all_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hermes_home = Path(tmp) / "custom-hermes"
            res = run_installer(
                "--target",
                "hermes",
                env_overrides={"HERMES_HOME": str(hermes_home)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            skills_root = hermes_home / "skills"
            for skill in ALL_SKILLS:
                skill_dir = skills_root / skill
                self.assertTrue((skill_dir / "SKILL.md").is_file())
                self.assertTrue((skill_dir / "references").is_dir())
                scripts = list((skill_dir / "scripts").glob("*.py"))
                self.assertGreaterEqual(len(scripts), 1)
                for script in scripts:
                    self.assertTrue(
                        bool(script.stat().st_mode & stat.S_IXUSR),
                        msg=f"Expected executable bit on {script}",
                    )

    def test_antigravity_config_dir_standalone_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ag_config = Path(tmp) / "ag-config"
            res = run_installer(
                "--target",
                "antigravity",
                env_overrides={"ANTIGRAVITY_CONFIG_DIR": str(ag_config)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            for skill in ALL_SKILLS:
                self.assertTrue((ag_config / "skills" / skill / "SKILL.md").is_file())

    def test_antigravity_plugin_bundle_layout_and_selected_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ag_config = Path(tmp) / "ag-config"
            res = run_installer(
                "--target",
                "antigravity-plugin",
                "--skills",
                "session-hygiene,clear-writing",
                env_overrides={"ANTIGRAVITY_CONFIG_DIR": str(ag_config)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            plugin_dir = ag_config / "plugins" / "session-hygiene"
            self.assertTrue((plugin_dir / "plugin.json").is_file())
            manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], "session-hygiene")
            self.assertTrue((plugin_dir / "assets" / "logo.svg").is_file())
            self.assertTrue((plugin_dir / "README.md").is_file())

            installed_skills = sorted(p.name for p in (plugin_dir / "skills").iterdir())
            self.assertEqual(installed_skills, ["clear-writing", "session-hygiene"])
            self.assertTrue((plugin_dir / "skills" / "session-hygiene" / "SKILL.md").is_file())
            self.assertTrue((plugin_dir / "skills" / "clear-writing" / "SKILL.md").is_file())
            self.assertFalse((plugin_dir / "skills" / "clean-engineering").exists())

    def test_codex_home_override_installs_all_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            codex_home = Path(tmp) / "custom-codex"
            res = run_installer(
                "--target",
                "codex",
                env_overrides={"CODEX_HOME": str(codex_home)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            for skill in ALL_SKILLS:
                self.assertTrue((codex_home / "skills" / skill / "SKILL.md").is_file())

    def test_claude_config_dir_override_installs_all_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            claude_dir = Path(tmp) / "custom-claude"
            res = run_installer(
                "--target",
                "claude-code",
                env_overrides={"CLAUDE_CONFIG_DIR": str(claude_dir)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            for skill in ALL_SKILLS:
                self.assertTrue((claude_dir / "skills" / skill / "SKILL.md").is_file())

    def test_dest_override_for_skill_target_and_precedence_over_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = Path(tmp) / "env-hermes"
            custom_dest = Path(tmp) / "explicit-dest"
            res = run_installer(
                "--target",
                "hermes",
                "--dest",
                str(custom_dest),
                env_overrides={"HERMES_HOME": str(env_dir)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            self.assertFalse(env_dir.exists())
            for skill in ALL_SKILLS:
                self.assertTrue((custom_dest / skill / "SKILL.md").is_file())

    def test_dest_override_for_antigravity_plugin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            custom_plugin_dest = Path(tmp) / "my-plugin"
            res = run_installer(
                "--target=antigravity-plugin",
                f"--dest={custom_plugin_dest}",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            self.assertTrue((custom_plugin_dest / "plugin.json").is_file())
            self.assertTrue((custom_plugin_dest / "assets" / "logo.svg").is_file())
            self.assertTrue((custom_plugin_dest / "README.md").is_file())
            for skill in ALL_SKILLS:
                self.assertTrue((custom_plugin_dest / "skills" / skill / "SKILL.md").is_file())

    def test_selective_skills_installs_only_requested_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            custom_dest = Path(tmp) / "selective"
            res = run_installer(
                "--target",
                "claude-code",
                "--skills",
                "session-hygiene,clear-writing",
                "--dest",
                str(custom_dest),
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            installed = sorted(p.name for p in custom_dest.iterdir())
            self.assertEqual(installed, ["clear-writing", "session-hygiene"])
            self.assertFalse((custom_dest / "clean-engineering").exists())

    def test_project_target_installs_into_existing_project_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = Path(tmp) / "my-repo"
            project_dir.mkdir()
            res = run_installer(
                "--target",
                "project",
                "--project-dir",
                str(project_dir),
                "--skills",
                "session-hygiene",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            agents_skills = project_dir / ".agents" / "skills"
            self.assertTrue((agents_skills / "session-hygiene" / "SKILL.md").is_file())
            self.assertFalse((agents_skills / "clear-writing").exists())


class TestInstallerDryRun(unittest.TestCase):
    def test_dry_run_creates_no_files_and_prints_resolved_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hermes_home = Path(tmp) / "dry-hermes"
            res = run_installer(
                "--target",
                "hermes",
                "--skills",
                "session-hygiene,clear-writing",
                "--dry-run",
                env_overrides={"HERMES_HOME": str(hermes_home)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertFalse(hermes_home.exists())
            self.assertIn(str(hermes_home / "skills" / "session-hygiene"), res.stdout)
            self.assertIn(str(hermes_home / "skills" / "clear-writing"), res.stdout)
            self.assertNotIn("clean-engineering", res.stdout)

    def test_dry_run_antigravity_plugin_creates_no_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ag_config = Path(tmp) / "dry-ag"
            res = run_installer(
                "--target",
                "antigravity-plugin",
                "--dry-run",
                env_overrides={"ANTIGRAVITY_CONFIG_DIR": str(ag_config)},
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertFalse(ag_config.exists())
            expected_plugin_dir = ag_config / "plugins" / "session-hygiene"
            self.assertIn(str(expected_plugin_dir), res.stdout)

    def test_dry_run_with_dest_creates_no_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "dry-dest"
            res = run_installer(
                "--target",
                "claude-code",
                "--dest",
                str(dest),
                "--dry-run",
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            self.assertFalse(dest.exists())
            self.assertIn(str(dest / "session-hygiene"), res.stdout)


class TestInstallerErrorHandling(unittest.TestCase):
    def test_nonexistent_project_dir_fails_cleanly_without_creating_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_project = Path(tmp) / "does-not-exist"
            res = run_installer(
                "--target",
                "project",
                "--project-dir",
                str(missing_project),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertFalse(missing_project.exists())
            self.assertIn("does not exist", res.stderr.lower())

    def test_nonexistent_dest_parent_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_parent_dest = Path(tmp) / "no-such-parent" / "skills"
            res = run_installer(
                "--target",
                "hermes",
                "--dest",
                str(missing_parent_dest),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertFalse(missing_parent_dest.parent.exists())
            self.assertIn("parent directory", res.stderr.lower())

    def test_dest_pointing_to_file_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            not_a_dir = Path(tmp) / "plain-file"
            not_a_dir.write_text("hello\n", encoding="utf-8")
            res = run_installer(
                "--target",
                "hermes",
                "--dest",
                str(not_a_dir),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("not a directory", res.stderr.lower())

    @unittest.skipIf(
        getattr(os, "geteuid", lambda: -1)() == 0,
        "Root ignores directory write permissions",
    )
    def test_unwritable_dest_parent_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            readonly_parent = Path(tmp) / "readonly"
            readonly_parent.mkdir()
            readonly_parent.chmod(0o555)
            try:
                res = run_installer(
                    "--target",
                    "hermes",
                    "--dest",
                    str(readonly_parent / "skills"),
                )
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("not writable", res.stderr.lower())
            finally:
                readonly_parent.chmod(0o755)

    def test_missing_or_invalid_target_fails_cleanly(self) -> None:
        missing = run_installer()
        self.assertEqual(missing.returncode, 2)
        self.assertIn("--target", missing.stderr)

        invalid = run_installer("--target", "not-a-platform")
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("Unsupported target", invalid.stderr)

    def test_missing_flag_values_fail_cleanly(self) -> None:
        for argv in (
            ("--target",),
            ("--target", "--dry-run"),
            ("--target", "hermes", "--skills"),
            ("--target", "hermes", "--dest"),
            ("--target", "project", "--project-dir"),
        ):
            with self.subTest(argv=argv):
                res = run_installer(*argv)
                self.assertEqual(res.returncode, 2, msg=f"argv={argv} stderr={res.stderr}")
                self.assertIn("requires a value", res.stderr)

    def test_empty_or_invalid_skills_fail_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "skills"
            for bad_skills in (
                "unknown-skill",
                "session-hygiene,",
                ",session-hygiene",
                "session-hygiene,,clear-writing",
                "   ",
                "../packaging",
            ):
                with self.subTest(skills=bad_skills):
                    res = run_installer(
                        "--target",
                        "hermes",
                        "--skills",
                        bad_skills,
                        "--dest",
                        str(dest),
                    )
                    self.assertEqual(res.returncode, 2, msg=f"skills={bad_skills!r}")
                    self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
