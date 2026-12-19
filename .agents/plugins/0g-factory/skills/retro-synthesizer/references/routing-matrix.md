# Kaizen Pattern-to-Primitive Routing Matrix

Always route each qualifying lesson cluster (`>= 2` occurrences or `1x critical`) to the **lightest-context, highest-reliability** Antigravity primitive:

| Pattern Type | Export Target | Context Cost | Why |
| :--- | :--- | :--- | :--- |
| Hard invariant / "never do X" (short, 1–3 lines) | Target repo `AGENTS.md` (`scope: project`) or `<plugin-root>/rules/AGENTS.md` (`scope: process`) | Always-on (strictly budget-capped: 24 KB/file, 20k tokens total) | Enforced unconditionally every session without needing skill activation |
| Multi-step fix, stack quirk, runbook, or checklist | New or updated `<plugin-root>/skills/<name>/SKILL.md` (with `scripts/` or `references/`) | Zero always-on cost (progressive disclosure) | Loaded only when relevant; keeps `AGENTS.md` lean |
| Deterministic check, safety guard, or gate | `<plugin-root>/hooks.json` + `hooks/*.py` (cross-platform canonical; legacy `hooks/*.ps1` delegates when applicable) | Zero prompt tokens | Enforced deterministically in code at `PreToolUse`, `PostToolUse`, or `Stop` — never relies on model memory |
| Role boundary, tool allowlist, or workflow handoff/schema gap | `<plugin-root>/agents/<role>.md` or `workflows/*.py` | Role-scoped | Tightens delegation contracts and schema enforcement directly |
| One-off or low-signal note (`count == 1`, `severity != critical`) | `factory/lessons/archive/` | Zero | Prevents noise and premature generalization |

## Deterministic-First Priority Rule

Whenever a recurring failure is **structural** — including I/O path/filename contracts, JSON schema completeness, exit-code checks, test-tampering guards, or command timeout bounds — **rank deterministic code, script, and hook enforcement strictly above prompt/skill prose edits**:

1. **Code / Script / Hook Guard (First Choice)**: Enforce the invariant deterministically in `<plugin-root>/hooks.json` + `hooks/*.py` (with legacy `hooks/*.ps1` parity/delegation), `workflows/*.py`, or skill `scripts/*.py`.
2. **Role / Workflow Contract**: Tighten `agents/<role>.md` checklists or handoff schemas when human-like judgment is still required (e.g., evaluating modified test assertions against a spec).
3. **Prompt / Skill / Rule Prose (Last Resort for Structural Bugs)**: Reserve `SKILL.md` and `AGENTS.md` prose for domain guidance and heuristics; never rely solely on prompt reminders to prevent recurring structural failures.

## Anti-Patterns to Reject

- Do **not** copy error stack traces or verbose multi-paragraph tutorials into `AGENTS.md`.
- Do **not** promote `scope: "project"` quirks (e.g., one repo's quirky env var) into `<plugin-root>/rules/AGENTS.md`.
- Do **not** weaken `pre_tool_safety.py` / `pre_tool_safety.ps1` hard-deny guards without explicit security justification in the proposal.
