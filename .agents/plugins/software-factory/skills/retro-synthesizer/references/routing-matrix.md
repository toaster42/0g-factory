# Kaizen Pattern-to-Primitive Routing Matrix

Always route each qualifying lesson cluster (`>= 2` occurrences or `1x critical`) to the **lightest-context, highest-reliability** Antigravity primitive:

| Pattern Type | Export Target | Context Cost | Why |
| :--- | :--- | :--- | :--- |
| Hard invariant / "never do X" (short, 1–3 lines) | Target repo `AGENTS.md` (`scope: project`) or `.agents/plugins/software-factory/rules/AGENTS.md` (`scope: process`) | Always-on (strictly budget-capped: 24 KB/file, 20k tokens total) | Enforced unconditionally every session without needing skill activation |
| Multi-step fix, stack quirk, runbook, or checklist | New or updated `.agents/plugins/software-factory/skills/<name>/SKILL.md` (with `scripts/` or `references/`) | Zero always-on cost (progressive disclosure) | Loaded only when relevant; keeps `AGENTS.md` lean |
| Deterministic check, safety guard, or gate | `.agents/plugins/software-factory/hooks.json` + `hooks/*.ps1` | Zero prompt tokens | Enforced deterministically in code at `PreToolUse`, `PostToolUse`, or `Stop` — never relies on model memory |
| Role boundary, tool allowlist, or workflow handoff/schema gap | `.agents/plugins/software-factory/agents/<role>.md` or `workflows/*.py` | Role-scoped | Tightens delegation contracts and schema enforcement directly |
| One-off or low-signal note (`count == 1`, `severity != critical`) | `factory/lessons/archive/` | Zero | Prevents noise and premature generalization |

## Anti-Patterns to Reject

- Do **not** copy error stack traces or verbose multi-paragraph tutorials into `AGENTS.md`.
- Do **not** promote `scope: "project"` quirks (e.g., one repo's quirky env var) into `.agents/plugins/software-factory/rules/AGENTS.md`.
- Do **not** weaken `pre_tool_safety.ps1` hard-deny guards without explicit security justification in the proposal.
