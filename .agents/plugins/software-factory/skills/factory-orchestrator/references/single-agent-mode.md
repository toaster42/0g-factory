# Single-Agent Sequential Mode (Android Studio / Standalone IDEs)

Use this playbook when running the Software Factory inside an IDE agent (such as **Gemini in Android Studio Agent Mode**) that supports `AGENTS.md` and `.agents/skills/` (`SKILL.md`), but does not provide Antigravity's `run_workflow`, `swarm`, `invoke_subagent`, or `hooks.json` runtime.

## 1. Resolve Factory Ledger & Target Paths

Check which workspace layout is open:
- **Standalone / Factory Root** (`./factory/` exists):
  - `factory_root = "."`
  - `target_project = "."` (or `"projects/<name>"` in a monorepo)
- **Nested Project Opened Directly** (e.g., Android Studio opened `projects/GlidePad/` directly, so `./factory/` does not exist, while `../../factory/` does):
  - `factory_root = "../../factory"` (or ask the user if writing outside the opened project root is blocked by IDE permissions)
  - `target_project = "projects/<name>"` (matching the folder name, e.g., `projects/GlidePad`)

## 2. Pre-Flight & Gate 1 Check

1. Confirm Gate 1 approval exists (`<factory_root>/runs/<run-id>/gate1-approved.json` or explicit user approval in chat for `SPEC-NNN`).
2. Run stack detection against the project root (`.` when opened directly in Android Studio):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "<skill-root>/../factory-stack-detect/scripts/detect_stack.ps1" -TargetPath "."
   ```
   For Android/Gradle projects like `GlidePad`, verify commands match `.\gradlew.bat :app:assembleDebug` and `.\gradlew.bat :app:testDebugUnitTest`.
3. Create `<factory_root>/runs/<run-id>/` if absent. (Skip `.active_run` lock expectations if `hooks.json` is not active, or write it for cross-tool consistency.)

## 3. Sequential Production Phases (Self-Contained Role Checklists)

Execute each phase sequentially in the active agent thread (or split disjoint waves across manual IDE chat tabs if desired):

1. **Architect Phase**:
   - Decompose `AC-1..N` from `SPEC-NNN` into an ordered list of tasks/waves with explicit file paths and `stack_profile` in `<factory_root>/runs/<run-id>/task-graph.json`.
   - Respect project invariants in `AGENTS.md` (for example, `P-04` edge-to-edge/IME rules in `GlidePad`).
2. **Builder Phase**:
   - Implement each wave cleanly, keeping edits scoped to the planned files.
   - Add or update unit/UI tests covering every `AC-N` in the spec.
3. **Adversarial Review & QA Loop (Max 3 Rounds)**:
   - Perform a strict self-review against `factory-qa-gate/references/review-rubric.md` (security, correctness, edge cases, no placeholder tests or silent regressions).
   - Run **every** non-empty command in `stack_profile` (`build`, `lint`, `typecheck`, `test`) and observe exit code `0`.
   - Map every `AC-1..N` to executed test/check evidence and write `<factory_root>/runs/<run-id>/verification-passed.json`.
   - If blocking defects survive 3 fix rounds, write `<factory_root>/runs/<run-id>/escalation-report.md` and stop for user guidance.

## 4. Lesson Capture & Gate 2 Handoff (Manual Enforcement)

Because `hooks.json` is inactive in Android Studio Agent Mode, enforce these gates explicitly:
1. **Capture non-obvious lessons**: Run `append_lesson.ps1` from the `record-lesson` skill (`-WorkspaceRoot "<parent-of-factory_root>"`) whenever you hit a non-obvious build/tooling/framework pitfall.
2. **Compile Release Packet**: Write `<factory_root>/runs/<run-id>/release-packet.md` (with `git status --short`, `git diff --stat`, executed verification commands, and AC matrix) using `factory-release`.
3. **Stop at Gate 2**: Never run `git push`, `gh pr create`, or merge branches autonomously. Present `release-packet.md` to the user and wait for explicit Gate 2 approval.
4. **Retro Gate**: Never silently modify `<skill-root>/`, `.agents/`, or factory rules during a feature run—write lessons to `<factory_root>/lessons/raw/` instead.
