#!/usr/bin/env bash
# Installs, updates, links, or uninstalls the Software Factory Antigravity plugin globally (macOS / Linux).
# Usage:
#   ./scripts/install-plugin.sh                        # Standalone copy to ~/.gemini/config/plugins/software-factory
#   ./scripts/install-plugin.sh --mode link            # Link repo in ~/.gemini/config/plugins.json
#   ./scripts/install-plugin.sh --uninstall            # Remove global copy / unlink from plugins.json
#   ./scripts/install-plugin.sh --config-dir /custom   # Override ~/.gemini/config

set -euo pipefail

MODE="copy"
CONFIG_DIR="${HOME}/.gemini/config"
UNINSTALL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:-}"
      shift 2
      ;;
    --config-dir)
      CONFIG_DIR="${2:-}"
      shift 2
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      sed -n '2,8p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SOURCE_PLUGINS_PARENT="${REPO_ROOT}/.agents/plugins"
SOURCE_PLUGIN_DIR="${SOURCE_PLUGINS_PARENT}/software-factory"
PLUGIN_NAME="software-factory"
GLOBAL_PLUGIN_DIR="${CONFIG_DIR}/plugins/${PLUGIN_NAME}"
PLUGINS_JSON="${CONFIG_DIR}/plugins.json"

if [[ ! -f "${SOURCE_PLUGIN_DIR}/plugin.json" ]]; then
  echo "Error: Cannot locate source plugin at '${SOURCE_PLUGIN_DIR}'." >&2
  exit 1
fi

if [[ "${UNINSTALL}" -eq 1 ]]; then
  echo "Uninstalling global Antigravity plugin '${PLUGIN_NAME}'..."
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
else
  echo "Invalid --mode '${MODE}'. Expected 'copy' or 'link'." >&2
  exit 1
fi

echo "Done! Antigravity discovers '${PLUGIN_NAME}' automatically on the next turn."
