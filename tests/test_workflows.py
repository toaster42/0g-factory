"""Tracked Python verification suite for Software Factory workflows, schemas, and checkpoint resumability."""

import ast
import asyncio
import hashlib
import json
import pathlib
import shutil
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
    for p in sorted(WF_DIR.glob("*.py")):
        src = p.read_text(encoding="utf-8")
        wrapped = "async def __wf__():\n" + "\n".join("    " + ln for ln in src.splitlines()) + "\n"
        ast.parse(wrapped, filename=str(p))
        assert "resolve_plugin_root" in src, f"Missing resolve_plugin_root in {p.name}"
        print(f"[PASS] ast.parse + resolve_plugin_root: {p.name}")


def test_json_manifests_and_eval_suite():
    manifest = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "software-factory"
    assert manifest.get("logo") == "assets/logo.svg"
    assert (PLUGIN_ROOT / manifest["logo"]).is_file()

    hooks = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
    assert "factory-stop-quality-gate" in hooks
    assert "factory-safety-gate" in hooks

    schema = json.loads((PLUGIN_ROOT / "templates" / "lesson.schema.json").read_text(encoding="utf-8"))
    for field in ("outcome", "verified_pattern", "evidence_ref"):
        assert field in schema["properties"]

    suite = json.loads((PLUGIN_ROOT / "evals" / "trigger-suite.json").read_text(encoding="utf-8"))
    assert len(suite["skills"]) == 7
    total = sum(len(v) for v in suite["skills"].values())
    assert total == 140, f"Expected 140 trigger queries, got {total}"
    print(f"[PASS] plugin.json (v{manifest['version']}), hooks.json, lesson.schema.json, and trigger-suite.json ({total} queries)")


async def _run_ship_mock(ws_dir, run_args, handler, logs=None, phases=None):
    ship_path = WF_DIR / "ship_feature.py"
    src = ship_path.read_text(encoding="utf-8")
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
    exec(compile(ast.parse(wrapped, filename=str(ship_path)), str(ship_path), "exec"), ns)
    await ns["__wf__"]()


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


if __name__ == "__main__":
    test_workflows_ast_and_portability()
    test_json_manifests_and_eval_suite()
    asyncio.run(test_ship_feature_checkpoint_resume())
    asyncio.run(test_ship_feature_live_parallel_checkoffs())
    asyncio.run(test_ship_feature_spec005_guards())
    print("ALL PYTHON WORKFLOW TESTS PASSED!")
