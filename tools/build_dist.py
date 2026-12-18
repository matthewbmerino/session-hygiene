#!/usr/bin/env python3
"""Validate and build cross-platform release packages for the Session Hygiene suite.

Enforces the open agentskills.io specification, Hermes Agent conventions,
Antigravity plugin schema, ZIP archive upload rules, and an automated privacy/
leak hygiene gate before emitting deterministic release archives + SHA256SUMS.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RESERVED_SKILL_WORDS = ("claude", "anthropic")
MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
FORBIDDEN_FILENAMES = {".DS_Store", "Thumbs.db"}
FORBIDDEN_DIR_NAMES = {"__pycache__", ".pytest_cache", ".git", "dist"}
FORBIDDEN_EXTENSIONS = {".pyc", ".pyo"}
ALLOWED_ANTIGRAVITY_PLUGIN_FIELDS = frozenset(
    {
        "name",
        "description",
        "displayName",
        "version",
        "author",
        "homepage",
        "repository",
        "logo",
        "suggestedPrompts",
        "disabled",
    }
)
ALLOWED_LOGO_EXTENSIONS = frozenset({".png", ".svg", ".jpg", ".jpeg", ".webp"})
MAX_SKILL_NAME_LEN = 64
MAX_DESCRIPTION_LEN = 1024
MAX_COMPATIBILITY_LEN = 500
MAX_SKILL_MD_LINES = 500
ZIP_FIXED_TIMESTAMP = (2026, 1, 1, 0, 0, 0)

_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("local_unix_user_path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("local_windows_user_path", re.compile(r"C:\\Users\\[A-Za-z0-9._-]+\\")),
    ("private_lan_ip", re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b")),
    ("tailscale_cgnat_ip", re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    (
        "personal_email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.com\b|users\.noreply\.github\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
)

_LEAK_SCAN_SKIP_FILES = {"build_dist.py"}


@dataclass(frozen=True)
class ValidationResult:
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def parse_frontmatter(markdown_text: str) -> tuple[dict[str, Any], str]:
    """Minimal, zero-dependency YAML frontmatter parser for SKILL.md files."""
    lines = markdown_text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("SKILL.md must begin with YAML frontmatter delimited by '---'.")

    end_index: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_index = idx
            break

    if end_index is None:
        raise ValueError("SKILL.md YAML frontmatter is missing a closing '---' line.")

    frontmatter_lines = lines[1:end_index]
    body = "\n".join(lines[end_index + 1 :])

    data: dict[str, Any] = {}
    idx = 0
    while idx < len(frontmatter_lines):
        raw_line = frontmatter_lines[idx]
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            idx += 1
            continue

        if raw_line.startswith((" ", "\t")):
            raise ValueError(f"Unexpected indentation in frontmatter: {raw_line!r}")

        if ":" not in raw_line:
            raise ValueError(f"Invalid frontmatter line (missing ':'): {raw_line!r}")

        key, raw_value = raw_line.split(":", 1)
        key = key.strip()
        value_str = raw_value.strip()

        if value_str in {">", ">-", "|", "|-"}:
            folded = value_str.startswith(">")
            block_lines: list[str] = []
            idx += 1
            while idx < len(frontmatter_lines):
                next_line = frontmatter_lines[idx]
                if next_line.startswith((" ", "\t")):
                    block_lines.append(next_line.strip())
                    idx += 1
                elif not next_line.strip():
                    block_lines.append("")
                    idx += 1
                else:
                    break
            joiner = " " if folded else "\n"
            data[key] = joiner.join(part for part in block_lines if part or not folded).strip()
            continue

        if value_str == "":
            nested: dict[str, str] = {}
            idx += 1
            while idx < len(frontmatter_lines):
                next_line = frontmatter_lines[idx]
                if not next_line.strip() or next_line.lstrip().startswith("#"):
                    idx += 1
                    continue
                if next_line.startswith((" ", "\t")):
                    if ":" not in next_line:
                        raise ValueError(f"Invalid nested frontmatter line: {next_line!r}")
                    n_key, n_val = next_line.split(":", 1)
                    nested[n_key.strip()] = _strip_quotes(n_val.strip())
                    idx += 1
                else:
                    break
            data[key] = nested
            continue

        data[key] = _strip_quotes(value_str)
        idx += 1

    return data, body


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _should_skip_path(path: Path) -> bool:
    if path.name in FORBIDDEN_FILENAMES:
        return True
    if any(part in FORBIDDEN_DIR_NAMES for part in path.parts):
        return True
    if path.suffix in FORBIDDEN_EXTENSIONS:
        return True
    return False


def _validate_relative_links(skill_dir: Path, md_file: Path) -> list[str]:
    errors: list[str] = []
    text = md_file.read_text(encoding="utf-8")
    resolved_root = skill_dir.resolve()

    for raw_target in MARKDOWN_LINK_RE.findall(text):
        target = raw_target.strip()
        if not target or target.startswith(("#", "http://", "https://", "mailto:")):
            continue
        path_only = target.split("#", 1)[0]
        if not path_only:
            continue
        candidate = (md_file.parent / path_only).resolve()
        try:
            candidate.relative_to(resolved_root)
        except ValueError:
            errors.append(
                f"Link in {md_file.relative_to(skill_dir)} escapes skill directory: {target}"
            )
            continue
        if not candidate.exists():
            errors.append(
                f"Broken link in {md_file.relative_to(skill_dir)}: {target}"
            )
    return errors


def discover_skill_dirs(skills_root: Path) -> list[Path]:
    if not skills_root.is_dir():
        return []
    return sorted(
        child
        for child in skills_root.iterdir()
        if child.is_dir() and not _should_skip_path(child)
    )


def validate_skill(skill_dir: Path) -> ValidationResult:
    """Validate a skill folder against agentskills.io, Claude, Hermes, and Antigravity."""
    errors: list[str] = []
    warnings: list[str] = []

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return ValidationResult(
            errors=(f"Missing required SKILL.md in {skill_dir}",),
            warnings=(),
        )

    raw_text = skill_md.read_text(encoding="utf-8")
    line_count = len(raw_text.splitlines())
    if line_count > MAX_SKILL_MD_LINES:
        warnings.append(
            f"{skill_dir.name}/SKILL.md is {line_count} lines (recommended <= {MAX_SKILL_MD_LINES})."
        )

    try:
        frontmatter, body = parse_frontmatter(raw_text)
    except ValueError as exc:
        return ValidationResult(errors=(f"{skill_dir.name}: {exc}",), warnings=tuple(warnings))

    name = frontmatter.get("name")
    if not isinstance(name, str) or not name:
        errors.append(f"{skill_dir.name}: Frontmatter 'name' is required.")
    else:
        if len(name) > MAX_SKILL_NAME_LEN:
            errors.append(f"{skill_dir.name}: Frontmatter 'name' exceeds {MAX_SKILL_NAME_LEN} chars.")
        if not SKILL_NAME_RE.match(name):
            errors.append(
                f"{skill_dir.name}: Frontmatter 'name' ({name!r}) must be lowercase letters, numbers, and single hyphens."
            )
        if name != skill_dir.name:
            errors.append(
                f"{skill_dir.name}: Frontmatter 'name' ({name!r}) must match parent folder name ({skill_dir.name!r})."
            )
        for reserved in RESERVED_SKILL_WORDS:
            if reserved in name:
                errors.append(
                    f"{skill_dir.name}: Frontmatter 'name' ({name!r}) contains reserved word {reserved!r}."
                )

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append(f"{skill_dir.name}: Frontmatter 'description' is required.")
    else:
        if len(description) > MAX_DESCRIPTION_LEN:
            errors.append(
                f"{skill_dir.name}: Frontmatter 'description' is {len(description)} chars (max {MAX_DESCRIPTION_LEN})."
            )
        if "<" in description or ">" in description:
            errors.append(
                f"{skill_dir.name}: Frontmatter 'description' must not contain XML/HTML angle brackets."
            )

    compatibility = frontmatter.get("compatibility")
    if compatibility is not None:
        if not isinstance(compatibility, str):
            errors.append(f"{skill_dir.name}: Frontmatter 'compatibility' must be a string.")
        elif len(compatibility) > MAX_COMPATIBILITY_LEN:
            errors.append(
                f"{skill_dir.name}: Frontmatter 'compatibility' exceeds {MAX_COMPATIBILITY_LEN} chars."
            )

    metadata = frontmatter.get("metadata")
    if metadata is not None:
        if not isinstance(metadata, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in metadata.items()
        ):
            errors.append(
                f"{skill_dir.name}: Frontmatter 'metadata' must be a flat string-to-string mapping."
            )

    if not body.strip():
        errors.append(f"{skill_dir.name}: SKILL.md markdown body must not be empty.")

    for md_file in sorted(skill_dir.rglob("*.md")):
        if not _should_skip_path(md_file):
            errors.extend(_validate_relative_links(skill_dir, md_file))

    return ValidationResult(errors=tuple(errors), warnings=tuple(warnings))


def validate_antigravity_plugin(plugin_dir: Path) -> ValidationResult:
    """Validate an Antigravity plugin.json manifest and referenced logo asset."""
    errors: list[str] = []
    warnings: list[str] = []

    manifest_path = plugin_dir / "plugin.json"
    if not manifest_path.is_file():
        return ValidationResult(errors=(f"Missing {manifest_path}",), warnings=())

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return ValidationResult(errors=(f"Invalid JSON in plugin.json: {exc}",), warnings=())

    if not isinstance(manifest, dict):
        return ValidationResult(errors=("plugin.json root must be a JSON object.",), warnings=())

    unknown_fields = set(manifest.keys()) - ALLOWED_ANTIGRAVITY_PLUGIN_FIELDS
    if unknown_fields:
        errors.append(f"Unknown top-level fields in plugin.json: {sorted(unknown_fields)}")

    name = manifest.get("name")
    if not isinstance(name, str) or not SKILL_NAME_RE.match(name):
        errors.append("plugin.json 'name' must be lowercase kebab-case.")

    description = manifest.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("plugin.json 'description' is required.")

    logo = manifest.get("logo")
    if logo is not None:
        if not isinstance(logo, str) or logo.startswith(("http://", "https://", "/")):
            errors.append("plugin.json 'logo' must be a relative file path.")
        else:
            logo_path = plugin_dir / logo
            if logo_path.suffix.lower() not in ALLOWED_LOGO_EXTENSIONS:
                errors.append(f"Unsupported logo extension: {logo_path.suffix}")
            elif not logo_path.is_file():
                errors.append(f"Referenced logo does not exist: {logo}")

    author = manifest.get("author")
    if author is not None:
        if isinstance(author, str):
            if not author.strip():
                errors.append("plugin.json 'author' string must be non-empty.")
        elif isinstance(author, dict):
            unknown_author_keys = set(author.keys()) - {"name", "url"}
            if unknown_author_keys:
                errors.append(
                    f"Unknown fields in plugin.json 'author': {sorted(unknown_author_keys)}"
                )
            author_name = author.get("name")
            if not isinstance(author_name, str) or not author_name.strip():
                errors.append("plugin.json 'author.name' must be a non-empty string.")
            author_url = author.get("url")
            if author_url is not None and (
                not isinstance(author_url, str) or not author_url.startswith("https://")
            ):
                errors.append("plugin.json 'author.url' must be an https:// URL string.")
        else:
            errors.append("plugin.json 'author' must be a string or object with 'name'.")

    prompts = manifest.get("suggestedPrompts")
    if prompts is not None:
        if (
            not isinstance(prompts, list)
            or len(prompts) > 3
            or not all(isinstance(p, str) and p.strip() for p in prompts)
        ):
            errors.append(
                "plugin.json 'suggestedPrompts' must be a list of up to 3 non-empty strings."
            )

    return ValidationResult(errors=tuple(errors), warnings=tuple(warnings))


def scan_for_leaks(repo_root: Path) -> ValidationResult:
    """Scan publishable repo text files for personal paths, private IPs, emails, or secrets."""
    errors: list[str] = []
    text_extensions = {".md", ".py", ".sh", ".ps1", ".json", ".yml", ".yaml", ".svg", ".txt"}

    for file_path in sorted(repo_root.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(repo_root)
        if _should_skip_path(rel):
            continue
        if rel.parts[0] == "tests":
            continue
        if file_path.name in _LEAK_SCAN_SKIP_FILES:
            continue
        if file_path.suffix and file_path.suffix.lower() not in text_extensions:
            continue
        raw_bytes = file_path.read_bytes()
        if b"\x00" in raw_bytes:
            continue
        content = raw_bytes.decode("utf-8", errors="ignore")
        for line_no, line in enumerate(content.splitlines(), start=1):
            for label, pattern in _LEAK_PATTERNS:
                if pattern.search(line):
                    errors.append(
                        f"Privacy gate failed ({label}) in {rel.as_posix()}:{line_no}"
                    )

    return ValidationResult(errors=tuple(errors), warnings=())


def _copy_clean_tree(src_dir: Path, dst_dir: Path) -> None:
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    for src_path in sorted(src_dir.rglob("*")):
        rel = src_path.relative_to(src_dir)
        if _should_skip_path(rel):
            continue
        dst_path = dst_dir / rel
        if src_path.is_dir():
            dst_path.mkdir(parents=True, exist_ok=True)
        elif src_path.is_file():
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)


def _write_deterministic_zip(source_dir: Path, root_folder_name: str, zip_path: Path) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(source_dir.rglob("*")):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(source_dir)
            if _should_skip_path(rel):
                continue
            arcname = f"{root_folder_name}/{rel.as_posix()}"
            info = zipfile.ZipInfo(filename=arcname, date_time=ZIP_FIXED_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            is_exec = bool(file_path.stat().st_mode & 0o111)
            info.external_attr = (0o755 if is_exec else 0o644) << 16
            zf.writestr(info, file_path.read_bytes())


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_distributions(repo_root: Path, dist_dir: Path) -> dict[str, str]:
    """Validate all skills, plugin manifest, and privacy gate, then build dist/ artifacts."""
    skills_root = repo_root / "skills"
    ag_src = repo_root / "packaging" / "antigravity"
    readme_src = repo_root / "README.md"

    skill_dirs = discover_skill_dirs(skills_root)
    if not skill_dirs:
        raise ValueError(f"No skills discovered under {skills_root}")

    all_errors: list[str] = []
    for skill_dir in skill_dirs:
        res = validate_skill(skill_dir)
        all_errors.extend(res.errors)

    ag_res = validate_antigravity_plugin(ag_src)
    all_errors.extend(ag_res.errors)

    leak_res = scan_for_leaks(repo_root)
    all_errors.extend(leak_res.errors)

    if all_errors:
        raise ValueError("Validation failed:\n- " + "\n- ".join(all_errors))

    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)

    outputs: dict[str, str] = {}
    zip_artifacts: list[Path] = []

    # 1. Clean unpacked skills + per-skill universal agentskills.io ZIPs
    unpacked_skills_root = dist_dir / "skills"
    for skill_dir in skill_dirs:
        name = skill_dir.name
        unpacked = unpacked_skills_root / name
        _copy_clean_tree(skill_dir, unpacked)

        skill_zip = dist_dir / f"{name}-skill.zip"
        _write_deterministic_zip(unpacked, name, skill_zip)
        outputs[f"{name}_skill_zip"] = str(skill_zip)
        zip_artifacts.append(skill_zip)

    # 2. Unified Antigravity plugin bundle (all skills + manifest + logo)
    ag_bundle = dist_dir / "session-hygiene-antigravity"
    _copy_clean_tree(ag_src, ag_bundle)
    for skill_dir in skill_dirs:
        _copy_clean_tree(
            unpacked_skills_root / skill_dir.name,
            ag_bundle / "skills" / skill_dir.name,
        )
    if readme_src.is_file():
        shutil.copy2(readme_src, ag_bundle / "README.md")

    ag_zip = dist_dir / "session-hygiene-suite-antigravity.zip"
    _write_deterministic_zip(ag_bundle, "session-hygiene", ag_zip)
    outputs["antigravity_plugin_dir"] = str(ag_bundle)
    outputs["antigravity_plugin_zip"] = str(ag_zip)
    zip_artifacts.append(ag_zip)

    # 3. SHA256SUMS.txt for release integrity verification
    checksums_path = dist_dir / "SHA256SUMS.txt"
    checksum_lines = [
        f"{_sha256_file(zp)}  {zp.name}" for zp in sorted(zip_artifacts, key=lambda p: p.name)
    ]
    checksums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    outputs["checksums"] = str(checksums_path)

    return outputs


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate and build cross-platform release packages for Session Hygiene."
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Run all spec and privacy validations without writing dist/ artifacts.",
    )
    parser.add_argument(
        "--dist",
        default="dist",
        help="Output directory for built packages (default: dist).",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    skill_dirs = discover_skill_dirs(repo_root / "skills")
    if not skill_dirs:
        print("ERROR: No skills found under skills/", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    for skill_dir in skill_dirs:
        res = validate_skill(skill_dir)
        errors.extend(res.errors)
        warnings.extend(res.warnings)

    ag_res = validate_antigravity_plugin(repo_root / "packaging" / "antigravity")
    errors.extend(ag_res.errors)
    warnings.extend(ag_res.warnings)

    leak_res = scan_for_leaks(repo_root)
    errors.extend(leak_res.errors)

    for warn in warnings:
        print(f"WARNING: {warn}", file=sys.stderr)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    if args.check_only:
        names = ", ".join(d.name for d in skill_dirs)
        print(f"Validation passed ({len(skill_dirs)} skills: {names}; Antigravity plugin; privacy gate).")
        return 0

    outputs = build_distributions(repo_root, repo_root / args.dist)
    print("Build succeeded. Artifacts created:")
    for label, path in outputs.items():
        print(f"  - {label}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
