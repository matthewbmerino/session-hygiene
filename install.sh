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
PROJECT_DIR_EXPLICIT=0
DEST_OVERRIDE=""
DEST_EXPLICIT=0
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: ./install.sh --target <platform> [--skills <list|all>] [--project-dir <path>] [--dest <path>] [--dry-run]

Targets:
  hermes              Install skill(s) to ${HERMES_HOME:-~/.hermes}/skills/
  antigravity-plugin  Install full plugin bundle to ${ANTIGRAVITY_CONFIG_DIR:-~/.gemini/config}/plugins/session-hygiene
  antigravity         Install standalone skill(s) to ${ANTIGRAVITY_CONFIG_DIR:-~/.gemini/config}/skills/
  codex               Install skill(s) to ${CODEX_HOME:-~/.codex}/skills/
  claude-code         Install skill(s) to ${CLAUDE_CONFIG_DIR:-~/.claude}/skills/
  project             Install skill(s) into <project-dir>/.agents/skills/

Options:
  --target <platform>     Target platform (required)
  --skills <list|all>     Comma-separated skill names or 'all' (default: all)
                          Available: session-hygiene, clear-writing, clean-engineering
  --project-dir <path>    Existing project directory for --target project (default: current directory)
  --dest <path>           Override destination directory directly (parent directory must exist)
  --dry-run               Print resolved destinations without creating or modifying files
  -h, --help              Show this help message

Environment overrides:
  HERMES_HOME             Base directory for Hermes Agent (default: ~/.hermes -> $HERMES_HOME/skills)
  ANTIGRAVITY_CONFIG_DIR  Base directory for Antigravity (default: ~/.gemini/config -> .../skills or .../plugins/session-hygiene)
  CODEX_HOME              Base directory for OpenAI Codex CLI (default: ~/.codex -> $CODEX_HOME/skills)
  CLAUDE_CONFIG_DIR       Base directory for Claude Code (default: ~/.claude -> $CLAUDE_CONFIG_DIR/skills)

For browser/desktop skill upload (no terminal needed):
  Use the universal agentskills.io ZIPs in dist/*-skill.zip.
EOF
}

die() {
  local msg="$1"
  local code="${2:-1}"
  echo "Error: ${msg}" >&2
  exit "$code"
}

strip_trailing_slashes() {
  local p="$1"
  while [[ "$p" != "/" && "$p" == */ ]]; do
    p="${p%/}"
  done
  printf '%s\n' "$p"
}

require_value() {
  local flag="$1"
  local val="${2:-}"
  if [[ -z "$val" || -z "${val//[[:space:]]/}" || "$val" == -* ]]; then
    echo "Error: ${flag} requires a value." >&2
    usage >&2
    exit 2
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      if [[ $# -lt 2 ]]; then
        echo "Error: --target requires a value." >&2
        usage >&2
        exit 2
      fi
      require_value "$1" "$2"
      TARGET="$2"
      shift 2
      ;;
    --target=*)
      TARGET="${1#*=}"
      require_value "--target" "$TARGET"
      shift
      ;;
    --skills)
      if [[ $# -lt 2 ]]; then
        echo "Error: --skills requires a value." >&2
        usage >&2
        exit 2
      fi
      require_value "$1" "$2"
      SKILLS_ARG="$2"
      shift 2
      ;;
    --skills=*)
      SKILLS_ARG="${1#*=}"
      require_value "--skills" "$SKILLS_ARG"
      shift
      ;;
    --project-dir)
      if [[ $# -lt 2 ]]; then
        echo "Error: --project-dir requires a value." >&2
        usage >&2
        exit 2
      fi
      require_value "$1" "$2"
      PROJECT_DIR="$2"
      PROJECT_DIR_EXPLICIT=1
      shift 2
      ;;
    --project-dir=*)
      PROJECT_DIR="${1#*=}"
      require_value "--project-dir" "$PROJECT_DIR"
      PROJECT_DIR_EXPLICIT=1
      shift
      ;;
    --dest)
      if [[ $# -lt 2 ]]; then
        echo "Error: --dest requires a value." >&2
        usage >&2
        exit 2
      fi
      require_value "$1" "$2"
      DEST_OVERRIDE="$2"
      DEST_EXPLICIT=1
      shift 2
      ;;
    --dest=*)
      DEST_OVERRIDE="${1#*=}"
      require_value "--dest" "$DEST_OVERRIDE"
      DEST_EXPLICIT=1
      shift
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
      echo "Error: Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "$TARGET" ]]; then
  echo "Error: Missing required --target option." >&2
  usage >&2
  exit 2
fi

case "$TARGET" in
  claude-code|codex|hermes|antigravity|antigravity-plugin|project) ;;
  *)
    echo "Error: Unsupported target '${TARGET}'." >&2
    usage >&2
    exit 2
    ;;
esac

is_valid_skill() {
  local candidate="$1"
  local known
  for known in "${ALL_SKILLS[@]}"; do
    if [[ "$known" == "$candidate" ]]; then
      return 0
    fi
  done
  return 1
}

skill_already_selected() {
  local candidate="$1"
  if [[ ${#SELECTED_SKILLS[@]} -eq 0 ]]; then
    return 1
  fi
  local existing
  for existing in "${SELECTED_SKILLS[@]}"; do
    if [[ "$existing" == "$candidate" ]]; then
      return 0
    fi
  done
  return 1
}

SELECTED_SKILLS=()
SKILLS_COMPACT="$(printf '%s' "$SKILLS_ARG" | tr -d '[:space:]')"
if [[ -z "$SKILLS_COMPACT" ]]; then
  die "--skills requires 'all' or a comma-separated list of skills (available: ${ALL_SKILLS[*]})." 2
fi

if [[ "$SKILLS_COMPACT" == "all" ]]; then
  SELECTED_SKILLS=("${ALL_SKILLS[@]}")
else
  if [[ "$SKILLS_ARG" == ,* || "$SKILLS_ARG" == *, ]]; then
    die "--skills contains an empty skill name in '${SKILLS_ARG}' (available: ${ALL_SKILLS[*]})." 2
  fi
  IFS=',' read -r -a RAW_SKILLS <<< "$SKILLS_ARG"
  for s in "${RAW_SKILLS[@]}"; do
    trimmed="${s#"${s%%[![:space:]]*}"}"
    trimmed="${trimmed%"${trimmed##*[![:space:]]}"}"
    if [[ -z "$trimmed" ]]; then
      die "--skills contains an empty skill name in '${SKILLS_ARG}' (available: ${ALL_SKILLS[*]})." 2
    fi
    if ! is_valid_skill "$trimmed" || [[ ! -d "${SKILLS_ROOT}/${trimmed}" ]]; then
      die "Unknown skill '${trimmed}' (available: ${ALL_SKILLS[*]})." 2
    fi
    if ! skill_already_selected "$trimmed"; then
      SELECTED_SKILLS+=("$trimmed")
    fi
  done
fi

if [[ ${#SELECTED_SKILLS[@]} -eq 0 ]]; then
  die "No valid skills selected (available: ${ALL_SKILLS[*]})." 2
fi

resolve_base_dir() {
  local env_name="$1"
  local env_val="$2"
  local default_rel="$3"
  if [[ -n "$env_val" ]]; then
    if [[ -z "${env_val//[[:space:]]/}" ]]; then
      die "${env_name} is set to whitespace; provide a valid directory path." 2
    fi
    strip_trailing_slashes "$env_val"
  else
    if [[ -z "${HOME:-}" ]]; then
      die "HOME is not set; set ${env_name} or pass --dest <path>." 1
    fi
    strip_trailing_slashes "${HOME}/${default_rel}"
  fi
}

check_creatable_dir() {
  local target_path="$1"
  local label="$2"
  if [[ -e "$target_path" ]]; then
    if [[ ! -d "$target_path" ]]; then
      die "${label} exists and is not a directory: ${target_path}" 1
    fi
    if [[ ! -w "$target_path" ]]; then
      die "${label} is not writable: ${target_path}" 1
    fi
    return 0
  fi
  local ancestor
  ancestor="$(dirname "$target_path")"
  while [[ "$ancestor" != "/" && "$ancestor" != "." && ! -e "$ancestor" ]]; do
    ancestor="$(dirname "$ancestor")"
  done
  if [[ ! -d "$ancestor" ]]; then
    die "Cannot create ${label} (${target_path}): ancestor is not a directory (${ancestor})." 1
  fi
  if [[ ! -w "$ancestor" ]]; then
    die "Cannot create ${label} (${target_path}): ancestor directory is not writable (${ancestor})." 1
  fi
}

# Validate --project-dir whenever explicitly supplied or used by --target project
if [[ "$PROJECT_DIR_EXPLICIT" -eq 1 ]] || [[ "$TARGET" == "project" && "$DEST_EXPLICIT" -eq 0 ]]; then
  PROJECT_DIR="$(strip_trailing_slashes "$PROJECT_DIR")"
  if [[ ! -e "$PROJECT_DIR" ]]; then
    die "Project directory does not exist: ${PROJECT_DIR} (create it first or pass an existing directory to --project-dir)." 1
  fi
  if [[ ! -d "$PROJECT_DIR" ]]; then
    die "Project path is not a directory: ${PROJECT_DIR}" 1
  fi
  if [[ ! -w "$PROJECT_DIR" ]]; then
    die "Project directory is not writable: ${PROJECT_DIR}" 1
  fi
fi

# Validate --dest strictly (immediate parent must exist and destination/parent must be writable)
if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
  DEST_OVERRIDE="$(strip_trailing_slashes "$DEST_OVERRIDE")"
  if [[ "$DEST_OVERRIDE" == "/" ]]; then
    die "Refusing to install directly into filesystem root '/'." 2
  fi
  dest_parent="$(dirname "$DEST_OVERRIDE")"
  if [[ ! -d "$dest_parent" ]]; then
    die "Parent directory for --dest does not exist: ${dest_parent} (create it first or pass a valid --dest path)." 1
  fi
  if [[ -e "$DEST_OVERRIDE" ]]; then
    if [[ ! -d "$DEST_OVERRIDE" ]]; then
      die "--dest exists and is not a directory: ${DEST_OVERRIDE}" 1
    fi
    if [[ ! -w "$DEST_OVERRIDE" ]]; then
      die "--dest directory is not writable: ${DEST_OVERRIDE}" 1
    fi
  else
    if [[ ! -w "$dest_parent" ]]; then
      die "Parent directory for --dest is not writable: ${dest_parent}" 1
    fi
  fi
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
  if [[ "$DEST_EXPLICIT" -eq 0 ]]; then
    check_creatable_dir "$root_dir" "${label} skills directory"
  fi
  if [[ "$DRY_RUN" -eq 0 ]]; then
    mkdir -p "$root_dir"
  fi
  for skill in "${SELECTED_SKILLS[@]}"; do
    copy_clean_skill "$skill" "${root_dir}/${skill}"
    if [[ "$DRY_RUN" -eq 0 ]]; then
      echo "Installed '${skill}' for ${label} at: ${root_dir}/${skill}"
    fi
  done
}

case "$TARGET" in
  claude-code)
    if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
      ROOT_DIR="$DEST_OVERRIDE"
    else
      CLAUDE_BASE="$(resolve_base_dir "CLAUDE_CONFIG_DIR" "${CLAUDE_CONFIG_DIR:-}" ".claude")"
      ROOT_DIR="${CLAUDE_BASE}/skills"
    fi
    install_skills_into_root "$ROOT_DIR" "Claude Code"
    ;;
  codex)
    if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
      ROOT_DIR="$DEST_OVERRIDE"
    else
      CODEX_BASE="$(resolve_base_dir "CODEX_HOME" "${CODEX_HOME:-}" ".codex")"
      ROOT_DIR="${CODEX_BASE}/skills"
    fi
    install_skills_into_root "$ROOT_DIR" "Codex CLI"
    ;;
  hermes)
    if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
      ROOT_DIR="$DEST_OVERRIDE"
    else
      HERMES_BASE="$(resolve_base_dir "HERMES_HOME" "${HERMES_HOME:-}" ".hermes")"
      ROOT_DIR="${HERMES_BASE}/skills"
    fi
    install_skills_into_root "$ROOT_DIR" "Hermes Agent"
    ;;
  antigravity)
    if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
      ROOT_DIR="$DEST_OVERRIDE"
    else
      AG_BASE="$(resolve_base_dir "ANTIGRAVITY_CONFIG_DIR" "${ANTIGRAVITY_CONFIG_DIR:-}" ".gemini/config")"
      ROOT_DIR="${AG_BASE}/skills"
    fi
    install_skills_into_root "$ROOT_DIR" "Antigravity"
    ;;
  antigravity-plugin)
    if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
      DEST="$DEST_OVERRIDE"
    else
      AG_BASE="$(resolve_base_dir "ANTIGRAVITY_CONFIG_DIR" "${ANTIGRAVITY_CONFIG_DIR:-}" ".gemini/config")"
      DEST="${AG_BASE}/plugins/session-hygiene"
      check_creatable_dir "$DEST" "Antigravity plugin directory"
    fi
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[dry-run] Would install Antigravity plugin (${SELECTED_SKILLS[*]}) into: ${DEST}"
      for skill in "${SELECTED_SKILLS[@]}"; do
        echo "[dry-run]   - skill '${skill}' -> ${DEST}/skills/${skill}"
      done
    else
      mkdir -p "$DEST"
      rm -rf "${DEST}/skills" "${DEST}/assets" "${DEST}/plugin.json" "${DEST}/README.md"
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
    if [[ "$DEST_EXPLICIT" -eq 1 ]]; then
      ROOT_DIR="$DEST_OVERRIDE"
    else
      ROOT_DIR="${PROJECT_DIR}/.agents/skills"
    fi
    install_skills_into_root "$ROOT_DIR" "project"
    ;;
esac
