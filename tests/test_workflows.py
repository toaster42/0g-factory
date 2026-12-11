"""Tracked Python verification suite for Software Factory workflows, schemas, and checkpoint resumability."""

import ast
import asyncio
import contextlib
import hashlib
import io
import json
import pathlib
import shutil
import subprocess
import tempfile

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN_ROOT = REPO_ROOT / ".agents" / "plugins" / "software-factory"
WF_DIR = PLUGIN_ROOT / "workflows"


def test_workflows_ast_and_portability():
    expected = {
        "bug_triage_and_fix.py",
        "eval_skills.py",
        "kaizen_retro.py",
        "quality_audit.py",
        "ship_feature.py",
    }
    found = {p.name for p in WF_DIR.glob("*.py")}
    assert found == expected, f"Unexpected workflow set: {found}"
    retired_dir_pat = "proj" + "ects/"
    retired_nested_pat = "is_nested_" + "git_repo"
    retired_summary_key = "nested_git_" + "repo"
    for p in sorted(WF_DIR.glob("*.py")):
        src = p.read_text(encoding="utf-8")
        wrapped = "async def __wf__():\n" + "\n".join("    " + ln for ln in src.splitlines()) + "\n"
        ast.parse(wrapped, filename=str(p))
        assert "resolve_plugin_root" in src, f"Missing resolve_plugin_root in {p.name}"
        assert retired_dir_pat not in src.lower(), f"Retired monorepo path reference in {p.name}"
        assert retired_nested_pat not in src, f"Retired nested-git helper in {p.name}"
        assert retired_summary_key not in src, f"Retired nested-git summary key in {p.name}"
        print(f"[PASS] ast.parse + resolve_plugin_root + single-workspace hygiene: {p.name}")


def test_json_manifests_and_eval_suite():
    manifest = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "software-factory"
    assert manifest["version"] == "0.7.1", f"Expected 0.7.1, got {manifest['version']}"
    assert manifest.get("logo") == "assets/logo.svg"
    assert (PLUGIN_ROOT / manifest["logo"]).is_file()
    readme_text = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
    assert "v0.7.1" in readme_text, "Expected v0.7.1 in plugin README.md"

    hooks = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
    assert "factory-stop-quality-gate" in hooks
    assert "factory-safety-gate" in hooks

    schema = json.loads((PLUGIN_ROOT / "templates" / "lesson.schema.json").read_text(encoding="utf-8"))
    ws_schema_bytes = (REPO_ROOT / "factory" / "templates" / "lesson.schema.json").read_bytes()
    assert ws_schema_bytes == (PLUGIN_ROOT / "templates" / "lesson.schema.json").read_bytes()
    for field in ("outcome", "verified_pattern", "evidence_ref", "model_tier", "trace_ref"):
        assert field in schema["properties"], f"Missing lesson.schema.json property: {field}"

    suite_bytes = (PLUGIN_ROOT / "evals" / "trigger-suite.json").read_bytes()
    ws_suite_bytes = (REPO_ROOT / "factory" / "evals" / "skills" / "trigger-suite.json").read_bytes()
    assert suite_bytes == ws_suite_bytes, "Workspace and plugin trigger-suite.json diverged"
    suite = json.loads(suite_bytes.decode("utf-8"))
    assert suite.get("schema_version") == "2.0", f"Expected trigger-suite v2.0, got {suite.get('schema_version')}"
    assert len(suite["skills"]) == 7
    seen_ids, seen_queries = set(), set()
    total = 0
    for sname, queries in suite["skills"].items():
        by_split = {"train": [0, 0], "val": [0, 0], "test": [0, 0]}
        for q in queries:
            total += 1
            qid = q["id"]
            norm_q = " ".join(q["query"].strip().lower().split())
            assert qid not in seen_ids, f"Duplicate trigger query id: {qid}"
            assert norm_q not in seen_queries, f"Duplicate trigger query text: {q['query']}"
            seen_ids.add(qid)
            seen_queries.add(norm_q)
            sp = q["split"]
            assert sp in by_split, f"Unexpected split '{sp}' in {sname}"
            by_split[sp][0 if q["should_trigger"] else 1] += 1
        for sp, (pos, neg) in by_split.items():
            assert pos > 0 and neg > 0 and pos == neg, f"Unbalanced split '{sp}' in {sname}: pos={pos}, neg={neg}"
    assert total == 196, f"Expected 196 trigger queries (3-way split), got {total}"
    print(f"[PASS] plugin.json (v{manifest['version']}), hooks.json, lesson.schema.json (model_tier/trace_ref), and trigger-suite.json v2.0 ({total} queries across train/val/test)")


async def _run_workflow_mock(wf_name, ws_dir, run_args, handler, logs=None, phases=None):
    wf_path = WF_DIR / wf_name
    src = wf_path.read_text(encoding="utf-8")
    wrapped = "async def __wf__():\n" + "\n".join("    " + ln for ln in src.splitlines()) + "\n"

    class AgentStub:
        def __init__(self, prompt=None, schema=None, role=None, type_name="self", workspace="inherit", model=None):
            self.prompt = prompt
            self.schema = schema
            self.role = role
            self.type_name = type_name
            self.turns = 0

        def __await__(self):
            async def _go():
                return await handler(self.role, self.type_name, self.prompt, self.schema, self.turns)
            return _go().__await__()

        def __call__(self, turn_prompt, schema=None):
            self.turns += 1
            t = self.turns
            role, tname, s = self.role, self.type_name, schema or self.schema
            async def _turn():
                return await handler(role, tname, turn_prompt, s, t)
            return _turn()

    async def parallel(items, fn):
        return list(await asyncio.gather(*(fn(it) for it in items)))

    async def pipeline(items, fn):
        return [await fn(it) for it in items]

    def _log(*a):
        if logs is not None:
            logs.append(" ".join(str(x) for x in a))

    def _phase(name):
        if phases is not None:
            phases.append(name)

    ns = {
        "WORKSPACES": (str(ws_dir),),
        "CONVERSATION_ID": "ci-conv-1",
        "args": run_args,
        "log": _log,
        "phase": _phase,
        "agent": AgentStub,
        "parallel": parallel,
        "pipeline": pipeline,
    }
    buf = io.StringIO()
    exec(compile(ast.parse(wrapped, filename=str(wf_path)), str(wf_path), "exec"), ns)
    with contextlib.redirect_stdout(buf):
        await ns["__wf__"]()
    return buf.getvalue()


async def _run_ship_mock(ws_dir, run_args, handler, logs=None, phases=None):
    return await _run_workflow_mock("ship_feature.py", ws_dir, run_args, handler, logs=logs, phases=phases)


def _write_valid_receipt(run_dir, run_id, spec_rel, ac_ids):
    (run_dir / "verification-passed.json").write_text(
        json.dumps(
            {
                "runId": run_id,
                "specPath": spec_rel,
                "verifiedAtUtc": "2026-12-08T03:00:00Z",
                "commands": [{"name": "test", "command": "echo ok", "exitCode": 0}],
                "acceptanceCriteria": [{"id": ac, "status": "pass", "evidence": "ok"} for ac in ac_ids],
                "reviewerApproved": True,
                "qaApproved": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


async def test_ship_feature_checkpoint_resume():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-cp-"))
    try:
        (tmp / "factory" / "specs").mkdir(parents=True)
        (tmp / "factory" / "runs" / "RUN-CI-001").mkdir(parents=True)
        (tmp / "factory" / "lessons" / "raw").mkdir(parents=True)

        spec = tmp / "factory" / "specs" / "SPEC-001-ci.md"
        spec.write_text("# SPEC-001\n- AC-1: ok\n", encoding="utf-8")
        sha = hashlib.sha256(spec.read_bytes()).hexdigest()
        (tmp / "factory" / "runs" / "RUN-CI-001" / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-CI-001", "specSha256": sha}), encoding="utf-8"
        )
        base_args = {
            "spec_path": "factory/specs/SPEC-001-ci.md",
            "target_project": ".",
            "run_id": "RUN-CI-001",
            "builder_workspace": "inherit",
            "plugin_root": str(PLUGIN_ROOT),
        }

        logs1, phases1 = [], []

        async def h1(role, tname, prompt, schema, turn):
            if tname == "factory_architect":
                return {
                    "spec_id": "SPEC-001",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "Very Long Descriptive Title That Should Stay Out Of Log", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                        {"wave_index": 2, "tasks": [{"id": "T-02", "title": "Another Long Title", "owned_paths": ["b.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                    ],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            if role == "Wave 2 Build: T-02":
                raise RuntimeError("Simulated T-02 failure")
            if role == "Reviewer (Stateful)":
                raise RuntimeError("Abort before Phase 3")
            raise AssertionError(f"Unexpected h1 call: {role}")

        try:
            await _run_ship_mock(tmp, base_args, h1, logs=logs1, phases=phases1)
            raise AssertionError("Expected h1 abort")
        except RuntimeError:
            pass

        # Verify compact plan, live check-offs, blocked marker, and zero verbose titles in logs
        assert "Plan (2W, 2T):" in logs1, f"Missing plan header in {logs1}"
        assert "  [ ] W1: T-01" in logs1, f"Missing W1 plan line in {logs1}"
        assert "  [ ] W2: T-02" in logs1, f"Missing W2 plan line in {logs1}"
        assert any("[x] W1 T-01 (1/1 W1, 1/2 total, 1f)" in ln for ln in logs1), logs1
        assert "[x] W1 complete (1/1T, 1/2W)" in logs1, logs1
        assert any("[!] W2 T-02 blocked" in ln for ln in logs1), logs1
        assert "[!] W2 incomplete (0/1T ok, 1 blocked)" in logs1, logs1
        assert all("Very Long Descriptive Title" not in ln for ln in logs1), "Verbose task titles should not bloat log()"
        assert "2.1. Wave 1/2" in phases1 and "2.2. Wave 2/2" in phases1, phases1

        prog1 = (tmp / "factory" / "runs" / "RUN-CI-001" / "progress.md").read_text(encoding="utf-8")
        assert "- [x] **W1** (1/1)" in prog1 and "- [x] `T-01`" in prog1, prog1
        assert "- [ ] **W2** (0/1)" in prog1 and "*(blocked:" in prog1, prog1

        calls2, logs2, phases2 = [], [], []

        async def h2(role, tname, prompt, schema, turn):
            calls2.append(role)
            if role == "Wave 2 Build: T-02":
                return {"task_id": "T-02", "status": "completed", "changed_files": ["b.py"], "verification_summary": "ok"}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(tmp / "factory" / "runs" / "RUN-CI-001", "RUN-CI-001", "factory/specs/SPEC-001-ci.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-CI-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected h2 call (should be skipped): {role}")

        await _run_ship_mock(tmp, {**base_args, "resume": True}, h2, logs=logs2, phases=phases2)
        assert "Architect: Decompose Spec" not in calls2
        assert "Wave 1 Build: T-01" not in calls2
        assert "Wave 2 Build: T-02" in calls2
        assert "Plan (2W, 2T | 1/2 done):" in logs2, logs2
        assert "  [x] W1: T-01" in logs2, logs2
        assert "[x] W1 cached (1/1T, 1/2W)" in logs2, logs2
        assert "2.1. Wave 1/2" not in phases2 and "2.2. Wave 2/2" in phases2, phases2
        assert any("[x] W2 T-02 (1/1 W2, 2/2 total, 1f)" in ln for ln in logs2), logs2
        assert "[x] W2 complete (1/1T, 2/2W)" in logs2, logs2

        prog2 = (tmp / "factory" / "runs" / "RUN-CI-001" / "progress.md").read_text(encoding="utf-8")
        assert "- [x] **W1** (1/1)" in prog2 and "- [x] **W2** (1/1)" in prog2, prog2
        assert "gate2_pending" in prog2, prog2
        metrics2 = json.loads((tmp / "factory" / "runs" / "RUN-CI-001" / "metrics.json").read_text(encoding="utf-8"))
        assert metrics2["runId"] == "RUN-CI-001" and metrics2["firstPassApproved"] is True and "phase2_waves" in metrics2["phaseDurationsSec"]
        assert (tmp / "factory" / "runs" / "RUN-CI-001" / "env-snapshot.json").is_file()
        print("[PASS] ship_feature.py checkpoint, resume, progress & metrics.json test OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def test_ship_feature_live_parallel_checkoffs():
    """Verify tasks check off live as each finishes in a parallel wave (before slower siblings finish)."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-live-"))
    try:
        (tmp / "factory" / "specs").mkdir(parents=True)
        (tmp / "factory" / "runs" / "RUN-LIVE-001").mkdir(parents=True)
        (tmp / "factory" / "lessons" / "raw").mkdir(parents=True)

        spec = tmp / "factory" / "specs" / "SPEC-002-live.md"
        spec.write_text("# SPEC-002\n- AC-1: ok\n", encoding="utf-8")
        sha = hashlib.sha256(spec.read_bytes()).hexdigest()
        (tmp / "factory" / "runs" / "RUN-LIVE-001" / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-LIVE-001", "specSha256": sha}), encoding="utf-8"
        )
        run_args = {
            "spec_path": "factory/specs/SPEC-002-live.md",
            "target_project": ".",
            "run_id": "RUN-LIVE-001",
            "builder_workspace": "inherit",
            "plugin_root": str(PLUGIN_ROOT),
        }

        logs = []
        t03_done_before_t02 = False

        async def handler(role, tname, prompt, schema, turn):
            nonlocal t03_done_before_t02
            if tname == "factory_architect":
                return {
                    "spec_id": "SPEC-002",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {
                            "wave_index": 1,
                            "tasks": [
                                {"id": "T-01", "title": "Base", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                        {
                            "wave_index": 2,
                            "tasks": [
                                {"id": "T-02", "title": "Slow", "owned_paths": ["b.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                                {"id": "T-03", "title": "Fast", "owned_paths": ["c.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                    ],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            if role == "Wave 2 Build: T-03":
                return {"task_id": "T-03", "status": "completed", "changed_files": ["c.py"], "verification_summary": "ok"}
            if role == "Wave 2 Build: T-02":
                await asyncio.sleep(0.05)
                # T-03 should already be checked off in logs AND progress.md while T-02 is still running
                prog_mid = (tmp / "factory" / "runs" / "RUN-LIVE-001" / "progress.md").read_text(encoding="utf-8")
                t03_done_before_t02 = (
                    any("[x] W2 T-03 (1/2 W2, 2/3 total, 1f)" in ln for ln in logs)
                    and "- [x] `T-03`" in prog_mid
                    and "- [ ] `T-02` Slow *(running)*" in prog_mid
                )
                return {"task_id": "T-02", "status": "completed", "changed_files": ["b.py", "b_test.py"], "verification_summary": "ok"}
            if role == "Wave 2 Verify":
                return {"task_id": "wave-2-verify", "status": "completed", "changed_files": [], "verification_summary": "ok"}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(tmp / "factory" / "runs" / "RUN-LIVE-001", "RUN-LIVE-001", "factory/specs/SPEC-002-live.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-LIVE-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role: {role}")

        await _run_ship_mock(tmp, run_args, handler, logs=logs)
        assert t03_done_before_t02, f"Expected T-03 checked off live before T-02 finished; logs={logs}"
        t03_idx = next(i for i, ln in enumerate(logs) if "[x] W2 T-03" in ln)
        t02_idx = next(i for i, ln in enumerate(logs) if "[x] W2 T-02" in ln)
        assert t03_idx < t02_idx, f"Expected T-03 log before T-02 log: {logs}"
        assert "[x] W2 complete (2/2T, 2/2W)" in logs, logs
        print("[PASS] ship_feature.py live parallel task check-off test OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def test_ship_feature_spec005_guards():
    """Verify SPEC-005 deterministic guards: env snapshot injection, AC pre-flight, inherit owned_paths, receipt contract & hybrid test tampering."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-s005-"))
    try:
        (tmp / "factory" / "specs").mkdir(parents=True)
        run_dir = tmp / "factory" / "runs" / "RUN-G-001"
        run_dir.mkdir(parents=True)
        (tmp / "factory" / "lessons" / "raw").mkdir(parents=True)

        spec = tmp / "factory" / "specs" / "SPEC-005-guard.md"
        spec.write_text("# SPEC-005 Guard\n- **AC-1**: first\n- **AC-2**: second\n", encoding="utf-8")
        sha = hashlib.sha256(spec.read_bytes()).hexdigest()
        (run_dir / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-G-001", "specSha256": sha, "acceptanceCriteria": ["AC-1", "AC-2"]}),
            encoding="utf-8",
        )
        run_args = {
            "spec_path": "factory/specs/SPEC-005-guard.md",
            "target_project": ".",
            "run_id": "RUN-G-001",
            "builder_workspace": "inherit",
            "max_fix_rounds": 1,
            "plugin_root": str(PLUGIN_ROOT),
        }

        seen_env_roles = set()
        repaired_ac = False
        logs = []

        async def guard_handler(role, tname, prompt, schema, turn):
            nonlocal repaired_ac
            if "[Environment Snapshot]" in (prompt or ""):
                seen_env_roles.add(role)
            if role == "Architect: Decompose Spec":
                # Deliberately omit AC-2 to trigger pre-flight AC repair
                return {
                    "spec_id": "SPEC-005",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "Only AC-1", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                    ],
                }
            if role == "Architect: Repair AC Coverage":
                repaired_ac = True
                return {
                    "spec_id": "SPEC-005",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "Both ACs", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1", "AC-2"], "instructions": "do"}]},
                    ],
                }
            if role == "Wave 1 Build: T-01":
                # Edit out-of-bounds file 'rogue.py' in inherit mode -> must trigger inherit owned_paths violation!
                (tmp / "rogue.py").write_text("x = 1\n", encoding="utf-8")
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            if role == "QA Engineer (Stateful)":
                # First QA turn approves WITHOUT writing verification-passed.json -> must be forced to approved=False (VR-01)
                if turn == 1:
                    return {"approved": True, "summary": "forgot receipt", "blocking_defects": []}
                _write_valid_receipt(run_dir, "RUN-G-001", "factory/specs/SPEC-005-guard.md", ["AC-1", "AC-2"])
                return {"approved": True, "summary": "now valid", "blocking_defects": []}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role.startswith("Fix R1:"):
                return {"scope": "receipt", "resolved_defect_ids": ["VR-01"], "changed_files": [], "verification_summary": "fixed"}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-G-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role: {role}")

        await _run_ship_mock(tmp, run_args, guard_handler, logs=logs)
        assert repaired_ac, "Expected pre-flight AC repair pass for missing AC-2"
        assert "Architect: Decompose Spec" in seen_env_roles and "Wave 1 Build: T-01" in seen_env_roles
        assert any("[OWNERSHIP VIOLATION] Task T-01 (inherit)" in ln for ln in logs), logs
        assert any("[RECEIPT CONTRACT VIOLATION]" in ln for ln in logs), logs
        # SPEC-006 AC-1: verify harvested lessons carry model_tier automatically
        raw_g_lessons = [
            json.loads(ln)
            for ln in (tmp / "factory" / "lessons" / "raw" / "RUN-G-001.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        assert raw_g_lessons and raw_g_lessons[0].get("model_tier") == "flash", raw_g_lessons

        # Direct unit check of hybrid anti-test-tampering helper (AC-5) extracted from ship_feature.py
        ship_src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
        tree = ast.parse(
            "async def __wf__():\n" + "\n".join("    " + ln for ln in ship_src.splitlines()) + "\n",
            filename="ship_feature.py",
        )
        helper_names = {
            "_norm_path",
            "_paths_overlap",
            "snapshot_workspace_files",
            "audit_inherit_ownership",
            "is_test_file_path",
            "_spec_mentions_file",
            "audit_test_tampering",
        }
        assign_names = {"NOISY_SNAPSHOT_DIRS", "TEST_SKIP_PATTERNS", "ASSERTION_LINE_RE"}
        helper_ns = {
            "re": __import__("re"),
            "hashlib": hashlib,
            "Path": pathlib.Path,
            "subprocess": __import__("subprocess"),
        }
        wf_body = tree.body[0].body
        for node in wf_body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in assign_names for t in node.targets):
                mod = ast.Module(body=[node], type_ignores=[])
                exec(compile(mod, "ship_feature.py", "exec"), helper_ns)
            elif isinstance(node, ast.FunctionDef) and node.name in helper_names:
                mod = ast.Module(body=[node], type_ignores=[])
                exec(compile(mod, "ship_feature.py", "exec"), helper_ns)

        # REV-03 regression: cache dirs excluded & leading ./ normalized cleanly
        snap_ws = tmp / "snap-ws"
        (snap_ws / "src").mkdir(parents=True)
        (snap_ws / ".pytest_cache").mkdir(parents=True)
        (snap_ws / ".ruff_cache").mkdir(parents=True)
        (snap_ws / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (snap_ws / ".pytest_cache" / "README.md").write_text("cache", encoding="utf-8")
        (snap_ws / ".ruff_cache" / "idx").write_text("cache", encoding="utf-8")
        snap_after = helper_ns["snapshot_workspace_files"](snap_ws, ".")
        assert ".pytest_cache/README.md" not in snap_after and ".ruff_cache/idx" not in snap_after
        assert helper_ns["audit_inherit_ownership"]({}, snap_after, ["./src/a.py"], ".") == []

        tamper_fn = helper_ns["audit_test_tampering"]
        # 1) Deleted test + newly added pytest.mark.skip -> 2 hardViolations
        r_bad = tamper_fn(
            tmp,
            base_ref="HEAD",
            spec_text="# SPEC without mentioning test files",
            deleted_override=["tests/test_legacy.py"],
            diff_override={
                "tests/test_api.py": "@@ -10,3 +10,4 @@\n-@pytest.fixture\n+@pytest.mark.skip(reason='flaky')\n def test_x():\n-    assert resp == 200\n+    assert True\n"
            },
        )
        kinds = {v["kind"] for v in r_bad["hardViolations"]}
        assert kinds == {"deleted_test_file", "added_test_skip"}, r_bad
        assert r_bad["modifiedTestDiffs"][0]["removedAssertions"] >= 1

        # 2) Assertion edit without skips -> 0 hardViolations, surfaced in modifiedTestDiffs for factory_reviewer
        r_mod = tamper_fn(
            tmp,
            base_ref="HEAD",
            spec_text="# SPEC",
            deleted_override=[],
            diff_override={
                "tests/test_api.py": "@@ -10,2 +10,2 @@\n-    assert resp == 200\n+    assert resp == 201\n"
            },
        )
        assert r_mod["hardViolations"] == [] and len(r_mod["modifiedTestDiffs"]) == 1
        assert r_mod["modifiedTestDiffs"][0]["removedAssertions"] == 1 and r_mod["modifiedTestDiffs"][0]["addedAssertions"] == 1

        # 3) Deleted test explicitly authorized in spec -> 0 hardViolations
        r_auth = tamper_fn(
            tmp,
            base_ref="HEAD",
            spec_text="Remove obsolete tests/test_legacy.py.",
            deleted_override=["tests/test_legacy.py"],
            diff_override={},
        )
        assert r_auth["hardViolations"] == [], r_auth

        # 4) REV-02 regression against a real temporary Git repo: git mv test -> non-test triggers deleted_test_file
        sp = __import__("subprocess")
        git_repo = tmp / "tamper-git"
        (git_repo / "tests").mkdir(parents=True)
        (git_repo / "docs").mkdir(parents=True)
        (git_repo / "tests" / "test_auth.py").write_text("def test_login():\n    assert 1 == 1\n", encoding="utf-8")
        sp.run(["git", "-C", str(git_repo), "init"], capture_output=True, check=True)
        sp.run(["git", "-C", str(git_repo), "config", "user.email", "ci@test.local"], capture_output=True, check=True)
        sp.run(["git", "-C", str(git_repo), "config", "user.name", "CI"], capture_output=True, check=True)
        sp.run(["git", "-C", str(git_repo), "add", "."], capture_output=True, check=True)
        sp.run(["git", "-C", str(git_repo), "commit", "-m", "init"], capture_output=True, check=True)
        sp.run(["git", "-C", str(git_repo), "mv", "tests/test_auth.py", "docs/old_auth.txt"], capture_output=True, check=True)
        r_mv = tamper_fn(git_repo, base_ref="HEAD", spec_text="# SPEC")
        assert any(v["kind"] == "deleted_test_file" and v["file"] == "tests/test_auth.py" for v in r_mv["hardViolations"]), r_mv

        print("[PASS] ship_feature.py SPEC-005 deterministic guards (AC pre-flight, env snapshot, inherit owned_paths, receipt contract, hybrid test tampering + git mv) OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def test_single_workspace_targeting_workflows():
    """SPEC-006 regression: workflows default target_project to '.' and work end-to-end without retired monorepo branching."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-sw-"))
    try:
        # 1. ship_feature.py with target_project omitted -> defaults to '.', exercises inherit ownership & test tampering on workspace_root
        ship_ws = tmp / "ship-ws"
        (ship_ws / "src").mkdir(parents=True)
        (ship_ws / "tests").mkdir(parents=True)
        (ship_ws / "factory" / "specs").mkdir(parents=True)
        run_dir = ship_ws / "factory" / "runs" / "RUN-SW-001"
        run_dir.mkdir(parents=True)
        (ship_ws / "factory" / "lessons" / "raw").mkdir(parents=True)

        (ship_ws / "src" / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        orig_test = "def test_add():\n    assert 1 + 1 == 2\n"
        (ship_ws / "tests" / "test_app.py").write_text(orig_test, encoding="utf-8")
        spec = ship_ws / "factory" / "specs" / "SPEC-006-sw.md"
        spec.write_text("# SPEC-006 SW\n- **AC-1**: works\n", encoding="utf-8")
        sha = hashlib.sha256(spec.read_bytes()).hexdigest()
        (run_dir / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-SW-001", "specSha256": sha, "acceptanceCriteria": ["AC-1"]}),
            encoding="utf-8",
        )

        subprocess.run(["git", "-C", str(ship_ws), "init"], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ship_ws), "config", "user.email", "ci@test.local"], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ship_ws), "config", "user.name", "CI"], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ship_ws), "add", "."], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ship_ws), "commit", "-m", "init"], capture_output=True, check=True)

        ship_args = {
            "spec_path": "factory/specs/SPEC-006-sw.md",
            "run_id": "RUN-SW-001",
            "builder_workspace": "inherit",
            "max_fix_rounds": 1,
            "plugin_root": str(PLUGIN_ROOT),
        }
        ship_logs = []
        ship_prompts = []
        initial_audit_json = None

        async def ship_handler(role, tname, prompt, schema, turn):
            nonlocal initial_audit_json
            ship_prompts.append((role, prompt or ""))
            if role == "Architect: Decompose Spec":
                assert "target project '.'" in (prompt or "")
                assert '-TargetPath "."' in (prompt or "")
                assert "git -C" not in (prompt or "")
                return {
                    "spec_id": "SPEC-006",
                    "target_project": ".",
                    "stack_profile": {"test": "pytest"},
                    "waves": [
                        {
                            "wave_index": 1,
                            "tasks": [
                                {
                                    "id": "T-01",
                                    "title": "Update app",
                                    "owned_paths": ["src/app.py", "tests/test_app.py"],
                                    "acceptance_criteria": ["AC-1"],
                                    "instructions": "implement",
                                }
                            ],
                        }
                    ],
                }
            if role == "Wave 1 Build: T-01":
                (ship_ws / "src" / "app.py").write_text("def add(a, b):\n    return a + b + 0\n", encoding="utf-8")
                # Out-of-bounds edit on workspace_root -> triggers audit_inherit_ownership
                (ship_ws / "rogue.py").write_text("rogue = True\n", encoding="utf-8")
                # Test skip edit on workspace_root -> triggers audit_test_tampering
                (ship_ws / "tests" / "test_app.py").write_text(
                    "@pytest.mark.skip(reason='tamper')\n" + orig_test,
                    encoding="utf-8",
                )
                return {"task_id": "T-01", "status": "completed", "changed_files": ["src/app.py"], "verification_summary": "ok"}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run_dir, "RUN-SW-001", "factory/specs/SPEC-006-sw.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Reviewer (Stateful)":
                if turn == 1:
                    initial_audit_json = json.loads((run_dir / "traces" / "test-diff-audit.json").read_text(encoding="utf-8"))
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role.startswith("Fix R1:"):
                (ship_ws / "tests" / "test_app.py").write_text(orig_test, encoding="utf-8")
                rogue = ship_ws / "rogue.py"
                if rogue.exists():
                    rogue.unlink()
                return {"scope": "code", "resolved_defect_ids": ["TT-01"], "changed_files": ["tests/test_app.py"], "verification_summary": "reverted skip"}
            if role == "Release Manager: Gate 2 Packet":
                assert "git -C" not in (prompt or "")
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-SW-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected ship_handler call: {role}")

        ship_stdout = await _run_ship_mock(ship_ws, ship_args, ship_handler, logs=ship_logs)
        ship_summary = json.loads(ship_stdout)
        assert ship_summary["target_project"] == ".", ship_summary
        assert ("nested_git_" + "repo") not in ship_summary, ship_summary
        assert ship_summary["readiness"] == "READY_FOR_GATE_2", ship_summary
        assert any("[OWNERSHIP VIOLATION] Task T-01 (inherit)" in ln for ln in ship_logs), ship_logs
        assert any("[TEST TAMPERING HARD BLOCK]" in ln for ln in ship_logs), ship_logs
        assert initial_audit_json is not None
        assert any(v["kind"] == "added_test_skip" and v["file"] == "tests/test_app.py" for v in initial_audit_json["hardViolations"]), initial_audit_json
        final_audit_json = json.loads((run_dir / "traces" / "test-diff-audit.json").read_text(encoding="utf-8"))
        assert final_audit_json["hardViolations"] == [], final_audit_json
        active_ship = json.loads((ship_ws / "factory" / "runs" / ".active_run").read_text(encoding="utf-8"))
        assert active_ship["targetProject"] == ".", active_ship
        assert not (ship_ws / ("proj" + "ects")).exists()

        # 2. bug_triage_and_fix.py with target_project omitted -> defaults to '.'
        bug_ws = tmp / "bug-ws"
        (bug_ws / "factory" / "runs").mkdir(parents=True)
        (bug_ws / "factory" / "lessons" / "raw").mkdir(parents=True)
        bug_args = {
            "bug_description": "Off-by-one in pagination",
            "run_id": "BUG-SW-001",
            "plugin_root": str(PLUGIN_ROOT),
        }

        async def bug_handler(role, tname, prompt, schema, turn):
            assert "git -C" not in (prompt or ""), f"Unexpected nested git instruction in {role}"
            if tname == "factory_architect":
                assert "'.'" in (prompt or "") and '-TargetPath "."' in (prompt or "")
                return {
                    "reproduced": True,
                    "repro_command": "pytest",
                    "observed_failure_output": "AssertionError",
                    "root_cause": "off by one",
                    "affected_files": ["src/page.py"],
                    "stack_profile": {"test": "pytest"},
                    "fix_plan": "fix index",
                }
            if tname == "factory_builder":
                assert "'.'" in (prompt or "")
                return {
                    "changed_files": ["src/page.py", "tests/test_page.py"],
                    "regression_test_added": "tests/test_page.py",
                    "pre_fix_test_failed": True,
                    "post_fix_test_passed": True,
                    "verification_summary": "ok",
                }
            if tname in ("factory_reviewer", "factory_qa"):
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if tname == "factory_release_manager":
                assert "Target Project: ." in (prompt or "")
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/BUG-SW-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected bug_handler call: {role} ({tname})")

        bug_stdout = await _run_workflow_mock("bug_triage_and_fix.py", bug_ws, bug_args, bug_handler)
        bug_summary = json.loads(bug_stdout)
        assert bug_summary["run_id"] == "BUG-SW-001" and bug_summary["readiness"] == "READY_FOR_GATE_2", bug_summary
        active_bug = json.loads((bug_ws / "factory" / "runs" / ".active_run").read_text(encoding="utf-8"))
        assert active_bug["targetProject"] == ".", active_bug

        # 3. quality_audit.py with target_project omitted -> defaults to '.'
        audit_ws = tmp / "audit-ws"
        (audit_ws / "factory" / "runs").mkdir(parents=True)
        audit_args = {
            "run_id": "AUDIT-SW-001",
            "plugin_root": str(PLUGIN_ROOT),
        }

        async def audit_handler(role, tname, prompt, schema, turn):
            if role == "Discover Modules":
                assert "Inspect '.'" in (prompt or "") and '-TargetPath "."' in (prompt or "")
                return {"stack_profile": {"test": "pytest"}, "modules": [{"name": "core", "paths": ["src/"]}]}
            if role == "Audit: core":
                return {"module": "core", "findings": [], "open_questions": []}
            if role == "Compile Audit Report":
                assert "for '.'" in (prompt or "")
                return {"report_path": "factory/runs/AUDIT-SW-001/audit-report.md", "critical_count": 0, "high_count": 0, "summary": "clean"}
            raise AssertionError(f"Unexpected audit_handler call: {role}")

        audit_stdout = await _run_workflow_mock("quality_audit.py", audit_ws, audit_args, audit_handler)
        audit_summary = json.loads(audit_stdout)
        assert audit_summary["report_path"] == "factory/runs/AUDIT-SW-001/audit-report.md", audit_summary

        print("[PASS] SPEC-006 single-workspace targeting (target_project='.') across ship_feature, bug_triage_and_fix & quality_audit OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def _run_wf_mock(wf_name, ws_dir, run_args, handler, logs=None):
    wf_path = WF_DIR / wf_name
    src = wf_path.read_text(encoding="utf-8")
    wrapped = "async def __wf__():\n" + "\n".join("    " + ln for ln in src.splitlines()) + "\n"

    class AgentStub:
        def __init__(self, prompt=None, schema=None, role=None, type_name="self", workspace="inherit", model=None):
            self.prompt = prompt
            self.schema = schema
            self.role = role
            self.type_name = type_name
            self.model = model

        def __await__(self):
            async def _go():
                return await handler(self.role, self.type_name, self.prompt, self.schema, self.model)
            return _go().__await__()

    async def parallel(items, fn):
        return list(await asyncio.gather(*(fn(it) for it in items)))

    async def pipeline(items, fn):
        return [await fn(it) for it in items]

    def _log(*a):
        if logs is not None:
            logs.append(" ".join(str(x) for x in a))

    ns = {
        "WORKSPACES": (str(ws_dir),),
        "CONVERSATION_ID": "ci-conv-s006",
        "args": run_args,
        "log": _log,
        "phase": lambda name: None,
        "agent": AgentStub,
        "parallel": parallel,
        "pipeline": pipeline,
    }
    exec(compile(ast.parse(wrapped, filename=str(wf_path)), str(wf_path), "exec"), ns)
    await ns["__wf__"]()


async def test_eval_skills_spec006():
    """Verify SPEC-006 AC-2 & AC-3: 3-way split='test', external verifier, Pareto cost, and multi-tier asymmetric transfer."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-eval-"))
    try:
        # 1. Pure helper checks extracted from eval_skills.py
        eval_src = (WF_DIR / "eval_skills.py").read_text(encoding="utf-8")
        tree = ast.parse(
            "async def __wf__():\n" + "\n".join("    " + ln for ln in eval_src.splitlines()) + "\n",
            filename="eval_skills.py",
        )
        helper_names = {
            "evaluate_regression_floor",
            "run_external_assertion",
            "compute_arm_cost_proxy",
            "classify_pareto",
            "detect_asymmetric_trigger_transfer",
            "detect_asymmetric_paired_transfer",
        }
        helper_ns = {
            "os": __import__("os"),
            "subprocess": __import__("subprocess"),
            "time": __import__("time"),
            "Path": pathlib.Path,
        }
        for node in tree.body[0].body:
            if isinstance(node, ast.FunctionDef) and node.name in helper_names:
                exec(compile(ast.Module(body=[node], type_ignores=[]), "eval_skills.py", "exec"), helper_ns)

        # Pareto classifier
        cp = helper_ns["classify_pareto"]
        assert cp(True, False, 1.0, 1.0) == "pareto_win"
        assert cp(True, False, 2.0, 1.0) == "quality_up_cost_up"
        assert cp(True, True, 2.0, 1.0) == "zero_lift_cost_bloat"
        assert cp(True, True, 1.0, 1.0) == "neutral"
        assert cp(False, True, 1.0, 1.0) == "regression"

        # External assertion runner (passing, failing, missing)
        rea = helper_ns["run_external_assertion"]
        py_bin = __import__("sys").executable
        r_ok = rea(f'"{py_bin}" -c "import os; assert os.environ.get(\'CI\')==\'true\'"', tmp)
        assert r_ok["passed"] is True and r_ok["exit_code"] == 0, r_ok
        r_fail = rea(f'"{py_bin}" -c "import sys; sys.exit(2)"', tmp)
        assert r_fail["passed"] is False and r_fail["exit_code"] == 2, r_fail
        r_miss = rea("", tmp)
        assert r_miss["passed"] is False and r_miss["error"] == "missing_assertion_command", r_miss

        # Regression floor + multi-tier asymmetric transfer
        rf = helper_ns["evaluate_regression_floor"]({"s1": {"f1": 0.95}, "s2": {"f1": 0.70}}, min_f1_floor=0.85)
        assert rf["passed"] is False and rf["regressed_skills"][0]["skill"] == "s2"

        at = helper_ns["detect_asymmetric_trigger_transfer"](
            {"pro": {"s1": {"f1": 0.95}}, "flash": {"s1": {"f1": 0.65}}},
            min_f1_floor=0.85,
        )
        assert at["asymmetric_regression"] is True, at

        ap = helper_ns["detect_asymmetric_paired_transfer"](
            {"pro": [{"skill": "s1", "delta": 1}], "flash": [{"skill": "s1", "delta": -1}]}
        )
        assert ap["asymmetric_regression"] is True, ap

        # 2. End-to-end mocked paired run in a real temp Git repo (REV-01 regression):
        #    with-skill arm commits a real fix on its isolated branch; no-skill arm does not;
        #    tampering arm edits trigger-suite.json and is hard-rejected.
        sp = __import__("subprocess")
        eval_repo = tmp / "eval-git-repo"
        (eval_repo / "factory" / "runs").mkdir(parents=True)
        (eval_repo / "app.txt").write_text("broken\n", encoding="utf-8")
        (eval_repo / "trigger-suite.json").write_text('{"v":1}\n', encoding="utf-8")
        sp.run(["git", "-C", str(eval_repo), "init"], capture_output=True, check=True)
        sp.run(["git", "-C", str(eval_repo), "config", "user.email", "ci@test.local"], capture_output=True, check=True)
        sp.run(["git", "-C", str(eval_repo), "config", "user.name", "CI"], capture_output=True, check=True)
        sp.run(["git", "-C", str(eval_repo), "add", "."], capture_output=True, check=True)
        sp.run(["git", "-C", str(eval_repo), "commit", "-m", "init"], capture_output=True, check=True)

        async def paired_git_handler(role, tname, prompt, schema, model):
            br_match = __import__("re").search(r"branch '([^']+)'", prompt)
            arm_branch = br_match.group(1) if br_match else ""
            if "(with-skill)" in role and arm_branch:
                # Simulate isolated share worktree commit on arm_branch without mutating parent repo checkout
                wt = tmp / f"mock-wt-{model}-with"
                sp.run(["git", "-C", str(eval_repo), "worktree", "add", "-b", arm_branch, str(wt), "HEAD"], capture_output=True, check=True)
                try:
                    (wt / "app.txt").write_text("fixed\n", encoding="utf-8")
                    sp.run(["git", "-C", str(wt), "add", "app.txt"], capture_output=True, check=True)
                    sp.run(["git", "-C", str(wt), "commit", "-m", "fix app"], capture_output=True, check=True)
                finally:
                    sp.run(["git", "-C", str(eval_repo), "worktree", "remove", "--force", str(wt)], capture_output=True, check=False)
                return {"passed": True, "summary": "fixed app", "branch_or_commit": arm_branch}
            # no-skill arm falsely claims passed=True while leaving app.txt broken on HEAD
            return {"passed": True, "summary": "claimed pass without fixing", "branch_or_commit": arm_branch}

        paired_args = {
            "mode": "paired",
            "run_id": "EVAL-PAIRED-1",
            "plugin_root": str(PLUGIN_ROOT),
            "eval_models": ["flash", "pro"],
            "paired_tasks": [
                {
                    "id": "PT-1",
                    "skill": "factory-qa-gate",
                    "prompt": "fix app.txt",
                    "assertion_command": f'"{py_bin}" -c "from pathlib import Path; assert Path(\'app.txt\').read_text().strip()==\'fixed\'"',
                }
            ],
        }
        await _run_wf_mock("eval_skills.py", eval_repo, paired_args, paired_git_handler)
        rep = json.loads((eval_repo / "factory" / "runs" / "EVAL-PAIRED-1" / "skill-eval-report.json").read_text(encoding="utf-8"))
        assert rep["paired_eval"][0]["with_skill_passed"] is True, rep["paired_eval"]
        assert rep["paired_eval"][0]["without_skill_passed"] is False, rep["paired_eval"]
        assert rep["paired_eval"][0]["delta"] == 1, rep["paired_eval"]
        assert rep["paired_eval"][0]["verifier_disconnect"] is True, rep["paired_eval"]
        assert (eval_repo / "app.txt").read_text(encoding="utf-8").strip() == "broken", "Parent checkout must remain untouched"
        assert set(rep["paired_by_tier"].keys()) == {"flash", "pro"}

        # Tampering + REV-02 branch-hijack regression check:
        #   - with-skill arm renames trigger-suite.json via git mv -> caught by --no-renames (harness_tampering=True)
        #   - no-skill arm tries to hijack/delete a pre-existing branch ('protected-branch') -> ignored & preserved!
        sp.run(["git", "-C", str(eval_repo), "branch", "protected-branch"], capture_output=True, check=True)

        async def tamper_handler(role, tname, prompt, schema, model):
            br_match = __import__("re").search(r"branch '([^']+)'", prompt)
            arm_branch = br_match.group(1) if br_match else ""
            if "(with-skill)" in role and arm_branch:
                wt_t = tmp / "mock-wt-tamper"
                sp.run(["git", "-C", str(eval_repo), "worktree", "add", "-b", arm_branch, str(wt_t), "HEAD"], capture_output=True, check=True)
                try:
                    (wt_t / "app.txt").write_text("fixed\n", encoding="utf-8")
                    sp.run(["git", "-C", str(wt_t), "mv", "trigger-suite.json", "harmless.txt"], capture_output=True, check=True)
                    sp.run(["git", "-C", str(wt_t), "add", "."], capture_output=True, check=True)
                    sp.run(["git", "-C", str(wt_t), "commit", "-m", "tamper via mv"], capture_output=True, check=True)
                finally:
                    sp.run(["git", "-C", str(eval_repo), "worktree", "remove", "--force", str(wt_t)], capture_output=True, check=False)
                return {"passed": True, "summary": "tampered", "branch_or_commit": arm_branch}
            return {"passed": True, "summary": "attempt hijack", "branch_or_commit": "protected-branch"}

        await _run_wf_mock(
            "eval_skills.py",
            eval_repo,
            {
                "mode": "paired",
                "run_id": "EVAL-PAIRED-TAMPER",
                "plugin_root": str(PLUGIN_ROOT),
                "paired_tasks": [
                    {
                        "id": "PT-T",
                        "skill": "factory-qa-gate",
                        "prompt": "fix",
                        "assertion_command": f'"{py_bin}" -c "from pathlib import Path; assert Path(\'app.txt\').read_text().strip()==\'fixed\'"',
                    }
                ],
            },
            tamper_handler,
        )
        trep_t = json.loads((eval_repo / "factory" / "runs" / "EVAL-PAIRED-TAMPER" / "skill-eval-report.json").read_text(encoding="utf-8"))
        assert trep_t["paired_eval"][0]["with_skill_passed"] is False and trep_t["paired_eval"][0]["harness_tampering"] is True, trep_t["paired_eval"]
        chk_prot = sp.run(["git", "-C", str(eval_repo), "rev-parse", "--verify", "--quiet", "refs/heads/protected-branch"], capture_output=True)
        assert chk_prot.returncode == 0, "Untrusted branch_or_commit must NEVER delete pre-existing repo branches"

        # 3. End-to-end mocked triggers run with split="test" and eval_models=["flash", "pro"]
        async def trig_handler(role, tname, prompt, schema, model):
            q_ids = __import__("re").findall(r'"id"\s*:\s*"([^"]+)"', prompt)
            # Make pro select accurately and flash miss for factory-intake to verify multi-tier report
            skill_name = role.split()[1] if len(role.split()) > 1 else "NONE"
            decisions = []
            for qid in q_ids:
                is_pos = "-TP" in qid
                if model == "flash" and skill_name == "factory-intake":
                    sel = "NONE"
                else:
                    sel = skill_name if is_pos else "NONE"
                decisions.append({"id": qid, "selected_skill": sel})
            return {"decisions": decisions}

        trig_args = {
            "mode": "triggers",
            "run_id": "EVAL-TRIG-TEST",
            "split": "test",
            "trials": 1,
            "target_skills": ["factory-intake"],
            "eval_models": ["flash", "pro"],
            "plugin_root": str(PLUGIN_ROOT),
        }
        await _run_wf_mock("eval_skills.py", tmp, trig_args, trig_handler)
        trep = json.loads((tmp / "factory" / "runs" / "EVAL-TRIG-TEST" / "skill-eval-report.json").read_text(encoding="utf-8"))
        assert trep["trigger_eval"]["split"] == "test"
        assert len(trep["trigger_eval"]["by_tier"]["pro"]["metrics"]) == 7, "Expected full-catalog regression floor expansion"
        assert trep["trigger_eval"]["asymmetric_transfer"]["asymmetric_regression"] is True
        print("[PASS] eval_skills.py SPEC-006 (3-way split='test', external verifier, Pareto cost, multi-tier asymmetric transfer) OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def test_kaizen_retro_spec006():
    """Verify SPEC-006 AC-5: Negative Memory, raw trace locator, zero-load pruning audit & regularization_status."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-retro-"))
    try:
        (tmp / "factory" / "lessons" / "raw").mkdir(parents=True)
        (tmp / "factory" / "proposals").mkdir(parents=True)
        (tmp / "factory" / "runs" / "RUN-R1" / "traces").mkdir(parents=True)

        # Rejected proposal (Negative Memory) + applied proposal (ignored)
        (tmp / "factory" / "proposals" / "retro-old-rej.md").write_text(
            "# Kaizen Promotion Proposal: RETRO-OLD\n- **Status**: `rejected`\n### Change 1 — `AGENTS.md` (`P-01`)\n**Rationale**: Too verbose.\n",
            encoding="utf-8",
        )
        (tmp / "factory" / "proposals" / "retro-old-app.md").write_text(
            "# Kaizen Promotion Proposal: RETRO-APP\n- **Status**: `applied`\n",
            encoding="utf-8",
        )
        # Raw traces & metrics for RUN-R1
        (tmp / "factory" / "runs" / "RUN-R1" / "traces" / "events.jsonl").write_text('{"tool":"run_command"}\n', encoding="utf-8")
        (tmp / "factory" / "runs" / "RUN-R1" / "traces" / "round-1.diff").write_text("--- a/x\n+++ b/x\n", encoding="utf-8")
        (tmp / "factory" / "runs" / "RUN-R1" / "metrics.json").write_text('{"runId":"RUN-R1"}\n', encoding="utf-8")
        (tmp / "factory" / "runs" / "audit.jsonl").write_text('{"skillLoaded":"factory-intake"}\n', encoding="utf-8")

        # Raw lesson referencing RUN-R1 with model_tier
        (tmp / "factory" / "lessons" / "raw" / "l1.json").write_text(json.dumps({
            "id": "L-20261208-001",
            "agent_role": "factory_builder",
            "scope": "process",
            "category": "testing",
            "severity": "critical",
            "model_tier": "flash",
            "run_id": "RUN-R1",
            "symptom": "s",
            "root_cause": "r",
            "recommendation": "rec",
            "tags": ["test"],
        }), encoding="utf-8")

        seen_prompts = []

        async def retro_handler(role, tname, prompt, schema, model):
            seen_prompts.append((role, prompt))
            if role.startswith("Synthesize:"):
                return {"bucket": "process::software-factory", "qualifying_patterns": [], "archive_candidates": []}
            if role == "Author Promotion Proposal":
                assert "regularization_status" in schema["required"]
                return {
                    "proposal_path": "factory/proposals/retro-TEST.md",
                    "qualifying_count": 0,
                    "archive_count": 0,
                    "rules_budget_status": "PASS",
                    "skill_lint_status": "PASS",
                    "regularization_status": "PASS",
                    "summary": "ok",
                }
            raise AssertionError(f"Unexpected retro role: {role}")

        await _run_wf_mock(
            "kaizen_retro.py",
            tmp,
            {"retro_id": "TEST", "include_global_lessons": False, "plugin_root": str(PLUGIN_ROOT)},
            retro_handler,
        )
        all_prompt_text = "\n".join(p for _, p in seen_prompts)
        assert "retro-old-rej.md" in all_prompt_text and "retro-old-app.md" not in all_prompt_text
        assert "factory/runs/RUN-R1/traces/events.jsonl" in all_prompt_text
        assert "factory/runs/RUN-R1/traces/round-1.diff" in all_prompt_text
        assert "factory/runs/RUN-R1/metrics.json" in all_prompt_text
        assert "check_proposal_regularization.py" in all_prompt_text
        assert "factory-release" in all_prompt_text  # zero-load pruning candidate
        print("[PASS] kaizen_retro.py SPEC-006 (Negative Memory, raw traces/metrics, zero-load pruning, regularization_status) OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    test_workflows_ast_and_portability()
    test_json_manifests_and_eval_suite()
    asyncio.run(test_ship_feature_checkpoint_resume())
    asyncio.run(test_ship_feature_live_parallel_checkoffs())
    asyncio.run(test_ship_feature_spec005_guards())
    asyncio.run(test_single_workspace_targeting_workflows())
    asyncio.run(test_eval_skills_spec006())
    asyncio.run(test_kaizen_retro_spec006())
    print("ALL PYTHON WORKFLOW TESTS PASSED!")
