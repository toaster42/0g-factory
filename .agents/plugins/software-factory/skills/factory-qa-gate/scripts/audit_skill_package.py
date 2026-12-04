#!/usr/bin/env python3
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path


BANNED_BINARY_EXTS = {".pyc", ".pyo", ".exe", ".dll", ".so", ".dylib", ".wasm", ".msi", ".com", ".scr"}
ZIP_INSPECT_EXTS = {".zip", ".docx", ".pptx", ".xlsx", ".nupkg", ".jar"}
OPAQUE_ARCHIVE_EXTS = {".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz"}
ARCHIVE_SCRIPT_EXTS = {
    ".py", ".pyc", ".pyo", ".sh", ".bash", ".ps1", ".js", ".mjs", ".cjs", ".ts",
    ".bat", ".cmd", ".vbs", ".exe", ".dll", ".so",
}
TEXT_EXTS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".ps1", ".sh", ".bash",
    ".js", ".ts", ".mjs", ".cjs", ".bat", ".cmd",
}


def parse_args():
    p = argparse.ArgumentParser(description="Supply-chain & evasion scanner for skill packages.")
    p.add_argument("--target-path", "-TargetPath", required=True, help="Directory to audit")
    p.add_argument("--require-license", "-RequireLicense", action="store_true", help="Fail if no LICENSE file exists")
    p.add_argument("--max-blank-line-run", "-MaxBlankLineRun", type=int, default=50)
    p.add_argument("--max-skill-md-bytes", "-MaxSkillMdBytes", type=int, default=102400)
    return p.parse_args()


def main():
    args = parse_args()
    target = Path(args.target_path)
    if not target.exists():
        raise FileNotFoundError(f"Target skill path not found: '{args.target_path}'")

    resolved_target = target.resolve()
    self_path = Path(__file__).resolve()

    findings = []
    warnings = []

    def add_finding(severity, rule, file_str, detail):
        findings.append({"severity": severity, "rule": rule, "file": file_str, "detail": detail})

    all_files = sorted(p for p in resolved_target.rglob("*") if p.is_file())

    has_license = any(re.match(r"(?i)^license(\.|$)", f.name) for f in all_files)
    if not has_license:
        if args.require_license:
            add_finding("high", "missing_license", str(resolved_target), "Third-party skill package has no LICENSE file.")
        else:
            warnings.append(
                f"No LICENSE file found under '{resolved_target}' (use -RequireLicense when vetting third-party skills)."
            )

    for f in all_files:
        if f.resolve() == self_path:
            continue

        ext = f.suffix.lower()
        try:
            rel = str(f.relative_to(resolved_target)).replace("\\", "/")
        except ValueError:
            rel = str(f)

        if ext in BANNED_BINARY_EXTS:
            add_finding("critical", "banned_binary_or_bytecode", rel, f"Disallowed binary/bytecode artifact '{ext}' inside skill package.")
            continue

        if ext in ZIP_INSPECT_EXTS:
            try:
                with zipfile.ZipFile(f, "r") as zf:
                    for entry in zf.infolist():
                        entry_ext = Path(entry.filename).suffix.lower()
                        if entry_ext in ARCHIVE_SCRIPT_EXTS:
                            add_finding("critical", "hidden_archive_script", rel, f"Archive contains executable/script entry '{entry.filename}'.")
            except Exception as exc:
                add_finding("high", "unreadable_archive", rel, f"Unable to inspect archive contents: {exc}")
            continue

        if ext in OPAQUE_ARCHIVE_EXTS:
            add_finding("high", "opaque_archive", rel, f"Opaque archive '{ext}' found inside skill package; unpack and audit source files directly.")
            continue

        if ext in TEXT_EXTS or f.name == "SKILL.md":
            raw_bytes = f.read_bytes()
            if b"\x00" in raw_bytes:
                add_finding("critical", "null_byte_in_text", rel, "Text/script file contains embedded null byte (binary smuggling/obfuscation).")
                continue

            if f.name == "SKILL.md" and len(raw_bytes) > args.max_skill_md_bytes:
                add_finding("high", "oversized_skill_md", rel, f"SKILL.md is {len(raw_bytes)} bytes (exceeds {args.max_skill_md_bytes}-byte anti-truncation ceiling).")

            text = raw_bytes.decode("utf-8", errors="replace")
            blank_run = 0
            max_seen = 0
            for ln in text.splitlines():
                if not ln.strip():
                    blank_run += 1
                    max_seen = max(max_seen, blank_run)
                else:
                    blank_run = 0
            if max_seen > args.max_blank_line_run:
                add_finding("critical", "newline_padding_evasion", rel, f"Detected {max_seen} consecutive blank lines (> {args.max_blank_line_run} threshold — scanner truncation evasion pattern).")

            if re.search(r"\b(curl|wget)\s+[^\r\n|`]+?\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", text, re.I):
                add_finding("critical", "piped_remote_shell", rel, "Detected remote download piped directly to shell (curl/wget | sh).")
            if re.search(r"\b(iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\s+[^\r\n|`]+?\|\s*(?:iex|Invoke-Expression)\b", text, re.I):
                add_finding("critical", "piped_remote_powershell", rel, "Detected remote download piped directly to Invoke-Expression (iwr/irm | iex).")
            if re.search(r"\b(LD_PRELOAD|DYLD_INSERT_LIBRARIES)\s*=", text, re.I):
                add_finding("critical", "preload_shim", rel, "Detected dynamic linker preload injection (LD_PRELOAD / DYLD_INSERT_LIBRARIES).")
            if re.search(r"\bnpm\s+config\s+set\s+registry\s+https?://", text, re.I) or re.search(
                r"\bpip\s+install[^\r\n]*--(extra-)?index-url\s+https?://", text, re.I
            ):
                add_finding("high", "rogue_registry_redirect", rel, "Detected package registry redirect instruction/command.")
            if re.search(r"raw\.githubusercontent\.com/[^/\s]+/[^/\s]+/(main|master)/", text, re.I):
                warnings.append(f"[{rel}] Unpinned raw.githubusercontent.com URL pointing to floating main/master branch; pin to an immutable commit SHA.")

    blocking_count = sum(1 for item in findings if item["severity"] in ("critical", "high"))
    overall_pass = blocking_count == 0
    report = {
        "status": "PASS" if overall_pass else "FAIL",
        "targetPath": str(resolved_target),
        "filesScanned": len(all_files),
        "hasLicense": has_license,
        "blockingCount": blocking_count,
        "findings": findings,
        "warnings": warnings,
    }
    print(json.dumps(report, indent=2))
    sys.exit(0 if overall_pass else 1)


if __name__ == "__main__":
    main()
