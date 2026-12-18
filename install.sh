#!/usr/bin/env bash
set -euo pipefail

# One-command installer for the Session Hygiene Suite (macOS / Linux)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_ROOT="${SCRIPT_DIR}/skills"
AG_PACKAGING="${SCRIPT_DIR}/packaging/antigravity"
ALL_SKILLS=("session-hygiene" "clear-writing" "clean-engineering")
TARGET=""
SKILLS_ARG="all"
PROJECT_DIR="$(pwd)"
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: ./install.sh --target <platform> [--skills <list|all>] [--project-dir <path>] [--dry-run]

Targets:
  hermes              Install skill(s) to ~/.hermes/skills/
  antigravity-plugin  Install full plugin bundle to ~/.gemini/config/plugins/session-hygiene
  antigravity         Install standalone skill(s) to ~/.gemini/config/skills/
  claude-code         Install skill(s) to ~/.claude/skills/
  project             Install skill(s) into <project-dir>/.agents/skills/

Skills (--skills):
  all                                  Install all 3 skills (default)
  session-hygiene                      Core AI desk maintenance only
  session-hygiene,clear-writing        Session maintenance + clear writing
  session-hygiene,clear-writing,clean-engineering

For browser/desktop skill upload (no terminal needed):
  Use the universal agentskills.io ZIPs in dist/*-skill.zip.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET="${2:-}"
      shift 2
      ;;
    --skills)
      SKILLS_ARG="${2:-all}"
      shift 2
      ;;
    --project-dir)
      PROJECT_DIR="${2:-}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "$TARGET" ]]; then
  usage >&2
  exit 2
fi

SELECTED_SKILLS=()
if [[ "$SKILLS_ARG" == "all" ]]; then
  SELECTED_SKILLS=("${ALL_SKILLS[@]}")
else
  IFS=',' read -r -a RAW_SKILLS <<< "$SKILLS_ARG"
  for s in "${RAW_SKILLS[@]}"; do
    trimmed="$(echo "$s" | tr -d '[:space:]')"
    if [[ ! -d "${SKILLS_ROOT}/${trimmed}" ]]; then
      echo "Unknown skill: ${trimmed} (available: ${ALL_SKILLS[*]})" >&2
      exit 2
    fi
    SELECTED_SKILLS+=("$trimmed")
  done
fi

copy_clean_skill() {
  local skill_name="$1"
  local dest="$2"
  local src="${SKILLS_ROOT}/${skill_name}"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] Would install '${skill_name}' into: ${dest}"
    return
  fi

  rm -rf "$dest"
  mkdir -p "$dest"
  cp "${src}/SKILL.md" "${dest}/SKILL.md"
  if [[ -d "${src}/references" ]]; then
    cp -R "${src}/references" "${dest}/references"
  fi
  if [[ -d "${src}/scripts" ]]; then
    mkdir -p "${dest}/scripts"
    for script in "${src}/scripts/"*.py; do
      [[ -e "$script" ]] || continue
      cp "$script" "${dest}/scripts/"
      chmod +x "${dest}/scripts/$(basename "$script")"
    done
  fi
}

install_skills_into_root() {
  local root_dir="$1"
  local label="$2"
  for skill in "${SELECTED_SKILLS[@]}"; do
    copy_clean_skill "$skill" "${root_dir}/${skill}"
    if [[ "$DRY_RUN" -eq 0 ]]; then
      echo "Installed '${skill}' for ${label} at: ${root_dir}/${skill}"
    fi
  done
}

case "$TARGET" in
  claude-code)
    install_skills_into_root "${HOME}/.claude/skills" "Claude Code"
    ;;
  hermes)
    install_skills_into_root "${HOME}/.hermes/skills" "Hermes Agent"
    ;;
  antigravity)
    install_skills_into_root "${HOME}/.gemini/config/skills" "Antigravity"
    ;;
  antigravity-plugin)
    DEST="${HOME}/.gemini/config/plugins/session-hygiene"
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[dry-run] Would install Antigravity plugin (${SELECTED_SKILLS[*]}) into: ${DEST}"
    else
      rm -rf "$DEST"
      mkdir -p "${DEST}/skills"
      cp "${AG_PACKAGING}/plugin.json" "${DEST}/plugin.json"
      cp -R "${AG_PACKAGING}/assets" "${DEST}/assets"
      cp "${SCRIPT_DIR}/README.md" "${DEST}/README.md"
      for skill in "${SELECTED_SKILLS[@]}"; do
        copy_clean_skill "$skill" "${DEST}/skills/${skill}"
      done
      echo "Installed Session Hygiene Antigravity plugin (${SELECTED_SKILLS[*]}) at: ${DEST}"
    fi
    ;;
  project)
    install_skills_into_root "${PROJECT_DIR}/.agents/skills" "project"
    ;;
  *)
    echo "Unsupported target: ${TARGET}" >&2
    usage >&2
    exit 2
    ;;
esac
