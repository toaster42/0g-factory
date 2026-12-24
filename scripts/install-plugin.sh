#!/usr/bin/env bash
# Installs, updates, links, or uninstalls the 0G Factory Antigravity plugin globally (macOS / Linux).
# Usage:
#   ./scripts/install-plugin.sh                        # Standalone copy to ~/.gemini/config/plugins/0g-factory
#   ./scripts/install-plugin.sh --mode link            # Link repo in ~/.gemini/config/plugins.json
#   ./scripts/install-plugin.sh --uninstall            # Remove global copy / unlink from plugins.json
#   ./scripts/install-plugin.sh --config-dir /custom   # Override ~/.gemini/config
#   ./scripts/install-plugin.sh --agents-skills-dir /custom  # Override ~/.agents/skills

set -euo pipefail

MODE="copy"
CONFIG_DIR="${HOME}/.gemini/config"
CONFIG_DIR_OVERRIDDEN=0
AGENTS_SKILLS_DIR=""
UNINSTALL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:-}"
      shift 2
      ;;
    --config-dir)
      CONFIG_DIR="${2:-}"
      CONFIG_DIR_OVERRIDDEN=1
      shift 2
      ;;
    --agents-skills-dir)
      AGENTS_SKILLS_DIR="${2:-}"
      shift 2
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      sed -n '2,9p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [[ -z "${AGENTS_SKILLS_DIR}" && "${CONFIG_DIR_OVERRIDDEN}" -eq 0 ]]; then
  AGENTS_SKILLS_DIR="${HOME}/.agents/skills"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SOURCE_PLUGINS_PARENT="${REPO_ROOT}/.agents/plugins"
SOURCE_PLUGIN_DIR="${SOURCE_PLUGINS_PARENT}/0g-factory"
PLUGIN_NAME="0g-factory"
GLOBAL_PLUGIN_DIR="${CONFIG_DIR}/plugins/${PLUGIN_NAME}"
CONFIG_SKILLS_DIR="${CONFIG_DIR}/skills"
PLUGINS_JSON="${CONFIG_DIR}/plugins.json"

SKILL_LINK_DIRS=("${CONFIG_SKILLS_DIR}")
if [[ -n "${AGENTS_SKILLS_DIR}" ]]; then
  SKILL_LINK_DIRS+=("${AGENTS_SKILLS_DIR}")
fi

sync_skill_symlinks() {
  local src_skills="$1"
  for dest_root in "${SKILL_LINK_DIRS[@]}"; do
    mkdir -p "${dest_root}"
    for skill_dir in "${src_skills}"/*; do
      [[ -d "${skill_dir}" ]] || continue
      local skill_name
      skill_name="$(basename "${skill_dir}")"
      local link_path="${dest_root}/${skill_name}"
      if [[ -L "${link_path}" ]]; then
        rm -f "${link_path}"
      elif [[ -e "${link_path}" ]]; then
        rm -rf "${link_path}"
      fi
      ln -s "${skill_dir}" "${link_path}"
      echo "[LINK] ${skill_name} -> ${skill_dir} (${dest_root})"
    done
  done
}

remove_skill_symlinks() {
  local src_skills="$1"
  for dest_root in "${SKILL_LINK_DIRS[@]}"; do
    [[ -d "${dest_root}" ]] || continue
    for skill_dir in "${src_skills}"/*; do
      [[ -d "${skill_dir}" ]] || continue
      local skill_name
      skill_name="$(basename "${skill_dir}")"
      local link_path="${dest_root}/${skill_name}"
      if [[ -L "${link_path}" ]]; then
        local target
        target="$(readlink "${link_path}" || true)"
        if [[ -z "${target}" || "${target}" == *"${PLUGIN_NAME}"* ]]; then
          rm -f "${link_path}"
          echo "[OK] Removed symlink ${link_path}"
        fi
      fi
    done
  done
}

warn_legacy_conflict() {
  if [[ -f "${PLUGINS_JSON}" ]] && command -v python3 >/dev/null 2>&1; then
    python3 - "${PLUGINS_JSON}" <<'PY'
import json, pathlib, sys
p_json = pathlib.Path(sys.argv[1])
try:
    cfg = json.loads(p_json.read_text(encoding="utf-8"))
except Exception:
    sys.exit(0)
for e in (cfg.get("entries") or []):
    ep = str(e.get("path", ""))
    inc = e.get("include_only") or []
    if "software-factory" in inc or "Software Factory" in ep:
        print(f"WARNING: Legacy 'software-factory' entry detected in '{p_json}' ({ep}). Remove it to prevent stale skills from conflicting with '0g-factory'.", file=sys.stderr)
PY
  fi
}

if [[ ! -f "${SOURCE_PLUGIN_DIR}/plugin.json" ]]; then
  echo "Error: Cannot locate source plugin at '${SOURCE_PLUGIN_DIR}'." >&2
  exit 1
fi

if [[ "${UNINSTALL}" -eq 1 ]]; then
  echo "Uninstalling global Antigravity plugin '${PLUGIN_NAME}'..."
  remove_skill_symlinks "${SOURCE_PLUGIN_DIR}/skills"
  if [[ -d "${GLOBAL_PLUGIN_DIR}" ]]; then
    rm -rf "${GLOBAL_PLUGIN_DIR}"
    echo "[OK] Removed ${GLOBAL_PLUGIN_DIR}"
  fi
  if [[ -f "${PLUGINS_JSON}" ]] && command -v python3 >/dev/null 2>&1; then
    python3 - "${PLUGINS_JSON}" "${SOURCE_PLUGINS_PARENT}" "${PLUGIN_NAME}" <<'PY'
import json, pathlib, sys
p_json = pathlib.Path(sys.argv[1])
src_parent = sys.argv[2].rstrip("/")
home_str = str(pathlib.Path.home()).rstrip("/")
home_rel = "~/" + src_parent[len(home_str) + 1:] if src_parent.startswith(home_str + "/") else src_parent
plugin = sys.argv[3]
cfg = json.loads(p_json.read_text(encoding="utf-8"))
entries = cfg.get("entries") or []
out = []
changed = False
for e in entries:
    ep = str(e.get("path", "")).rstrip("/")
    if ep in (src_parent, home_rel):
        inc = [x for x in (e.get("include_only") or []) if x != plugin]
        if e.get("include_only") and inc:
            e["include_only"] = inc
            out.append(e)
        changed = True
    else:
        out.append(e)
if changed:
    cfg["entries"] = out
    p_json.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Unlinked '{plugin}' from {p_json}")
PY
  fi
  echo "Done!"
  exit 0
fi

if [[ "${MODE}" == "copy" ]]; then
  mkdir -p "${CONFIG_DIR}/plugins"
  rm -rf "${GLOBAL_PLUGIN_DIR}"
  cp -R "${SOURCE_PLUGIN_DIR}" "${GLOBAL_PLUGIN_DIR}"
  echo "[OK] Installed ${PLUGIN_NAME} -> ${GLOBAL_PLUGIN_DIR}"
  sync_skill_symlinks "${GLOBAL_PLUGIN_DIR}/skills"
elif [[ "${MODE}" == "link" ]]; then
  mkdir -p "${CONFIG_DIR}"
  python3 - "${PLUGINS_JSON}" "${SOURCE_PLUGINS_PARENT}" "${PLUGIN_NAME}" <<'PY'
import json, pathlib, sys
p_json = pathlib.Path(sys.argv[1])
src_parent = sys.argv[2].rstrip("/")
home_str = str(pathlib.Path.home()).rstrip("/")
entry_path = "~/" + src_parent[len(home_str) + 1:] if src_parent.startswith(home_str + "/") else src_parent
plugin = sys.argv[3]
cfg = json.loads(p_json.read_text(encoding="utf-8")) if p_json.is_file() else {}
entries = cfg.setdefault("entries", [])
matched = next((e for e in entries if str(e.get("path", "")).rstrip("/") in (src_parent, entry_path)), None)
if matched is None:
    entries.append({"path": entry_path, "include_only": [plugin]})
elif "include_only" in matched and plugin not in matched["include_only"]:
    matched["include_only"].append(plugin)
p_json.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Linked '{plugin}' via {p_json} -> {entry_path}")
PY
  sync_skill_symlinks "${SOURCE_PLUGIN_DIR}/skills"
else
  echo "Invalid --mode '${MODE}'. Expected 'copy' or 'link'." >&2
  exit 1
fi

warn_legacy_conflict

echo "Done! Antigravity discovers '${PLUGIN_NAME}' automatically on the next turn."
