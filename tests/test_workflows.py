"""Tracked Python verification suite for 0G Factory workflows, schemas, and checkpoint resumability."""

import ast
import asyncio
import contextlib
import hashlib
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN_ROOT = REPO_ROOT / ".agents" / "plugins" / "0g-factory"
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
        compile(src, str(p), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        assert "resolve_plugin_root" in src, f"Missing resolve_plugin_root in {p.name}"
        assert retired_dir_pat not in src.lower(), f"Retired monorepo path reference in {p.name}"
        assert retired_nested_pat not in src, f"Retired nested-git helper in {p.name}"
        assert retired_summary_key not in src, f"Retired nested-git summary key in {p.name}"
        print(f"[PASS] ast.parse + resolve_plugin_root + single-workspace hygiene: {p.name}")


def test_json_manifests_and_eval_suite():
    manifest = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "0g-factory"
    import re as _re
    ver = str(manifest.get("version") or "")
    assert _re.fullmatch(r"\d+\.\d+\.\d+", ver), f"Expected semver version in plugin.json, got {ver!r}"
    assert manifest.get("logo") == "assets/logo.svg"
    assert (PLUGIN_ROOT / manifest["logo"]).is_file()
    expected_ver_tag = f"v{ver}"
    readme_text = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
    assert expected_ver_tag in readme_text, f"Expected {expected_ver_tag} in plugin README.md"
    root_readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert expected_ver_tag in root_readme_text, f"Expected {expected_ver_tag} in root README.md"
    docs_index = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert expected_ver_tag in docs_index, f"Expected {expected_ver_tag} in docs/index.html"
    ship_src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
    assert f'return "{ver}"' in ship_src, f"Expected read_plugin_version() fallback '{ver}' in ship_feature.py"

    pricing = json.loads((PLUGIN_ROOT / "templates" / "model-pricing.json").read_text(encoding="utf-8"))
    assert isinstance(pricing.get("schemaVersion"), str) and pricing["schemaVersion"]
    assert isinstance(pricing.get("models"), dict) and pricing["models"]
    for m_name, rate in pricing["models"].items():
        for rk in ("inputPer1M", "cacheReadPer1M", "outputPer1M"):
            assert isinstance(rate.get(rk), (int, float)) and not isinstance(rate.get(rk), bool) and rate[rk] >= 0, (m_name, rate)
    assert isinstance(pricing.get("modelPatterns"), list) and pricing["modelPatterns"]
    for item in pricing["modelPatterns"]:
        assert isinstance(item.get("pattern"), str) and item["pattern"]
        for rk in ("inputPer1M", "cacheReadPer1M", "outputPer1M"):
            assert isinstance(item.get(rk), (int, float)) and not isinstance(item.get(rk), bool) and item[rk] >= 0, item
    assert isinstance(pricing.get("tierFallbacks"), dict)
    for tier in ("pro", "flash", "flash_lite", "inherit", "unknown"):
        rate = pricing["tierFallbacks"].get(tier)
        assert isinstance(rate, dict), f"Missing tierFallbacks['{tier}']"
        for rk in ("inputPer1M", "cacheReadPer1M", "outputPer1M"):
            assert isinstance(rate.get(rk), (int, float)) and not isinstance(rate.get(rk), bool) and rate[rk] >= 0, (tier, rate)

    plugin_prd_bytes = (PLUGIN_ROOT / "templates" / "prd.template.md").read_bytes()
    ws_prd_bytes = (REPO_ROOT / "factory" / "templates" / "prd.template.md").read_bytes()
    assert plugin_prd_bytes == ws_prd_bytes, "Workspace and plugin prd.template.md diverged"
    prd_text = plugin_prd_bytes.decode("utf-8")
    assert "- **Track**:" in prd_text, "Missing '- **Track**:' in prd.template.md"
    assert "### Public Docs & Project Page Impact" in prd_text, "Missing '### Public Docs & Project Page Impact' in prd.template.md"
    assert "### Roadmap Alignment Check" in prd_text, "Missing '### Roadmap Alignment Check' in prd.template.md"

    plugin_rm_path = PLUGIN_ROOT / "templates" / "roadmap.template.md"
    ws_rm_path = REPO_ROOT / "factory" / "templates" / "roadmap.template.md"
    assert plugin_rm_path.is_file(), f"Missing {plugin_rm_path}"
    assert ws_rm_path.is_file(), f"Missing {ws_rm_path}"
    plugin_rm_bytes = plugin_rm_path.read_bytes()
    ws_rm_bytes = ws_rm_path.read_bytes()
    assert plugin_rm_bytes == ws_rm_bytes, "Workspace and plugin roadmap.template.md diverged"
    rm_text = plugin_rm_bytes.decode("utf-8")
    for sec in (
        "Shipped",
        "Minor Patches",
        "Now",
        "Next",
        "Later",
        "Risks / Dependencies",
        "Open Questions",
    ):
        assert sec in rm_text, f"Missing '{sec}' in roadmap.template.md"

    plugin_rp_bytes = (PLUGIN_ROOT / "templates" / "release-packet.template.md").read_bytes()
    ws_rp_bytes = (REPO_ROOT / "factory" / "templates" / "release-packet.template.md").read_bytes()
    assert plugin_rp_bytes == ws_rp_bytes, "Workspace and plugin release-packet.template.md diverged"
    rp_text = plugin_rp_bytes.decode("utf-8")
    assert "## 4. Adversarial Review & Remediation Summary" in rp_text
    sec4 = rp_text.split("## 4. Adversarial Review & Remediation Summary", 1)[1].split("## 5.", 1)[0]
    assert "Patch Risk" in sec4, "Missing 'Patch Risk' in release-packet.template.md Section 4"
    assert "Blast Radius" in sec4, "Missing 'Blast Radius' in release-packet.template.md Section 4"
    assert "low | medium | high" in sec4.replace("`", ""), "Missing 'low | medium | high' in release-packet.template.md Section 4"
    assert "## 5. Efficiency & Cost Telemetry" in rp_text
    sec5 = rp_text.split("## 5. Efficiency & Cost Telemetry", 1)[1].split("## 6.", 1)[0]
    for marker in (
        "ACs Passed",
        "Tokens",
        "Cache Hit Rate",
        "Estimated Spend (USD)",
        "Cost per AC ($/AC)",
        "Tokens per AC",
        "Budget Cap Status",
    ):
        assert marker in sec5, f"Missing '{marker}' in release-packet.template.md Section 5"
    assert "## 6. Linear Walkthrough & Key Trade-Offs" in rp_text
    sec6 = rp_text.split("## 6. Linear Walkthrough & Key Trade-Offs", 1)[1].split("## 7.", 1)[0]
    assert "Rejected Alternatives" in sec6, "Missing 'Rejected Alternatives' in release-packet.template.md Section 6"
    assert "## 7. Spec Delta & Public Docs Reconciliation" in rp_text
    sec7 = rp_text.split("## 7. Spec Delta & Public Docs Reconciliation", 1)[1].split("## 8.", 1)[0]
    assert "Public Docs" in sec7, "Missing 'Public Docs' in release-packet.template.md Section 7"
    for heading in (
        "## 8. Kaizen Lessons Captured",
        "## 9. Rollback Plan",
        "## 10. Gate 2 Approval Checklist",
    ):
        assert heading in rp_text, f"Missing '{heading}' in release-packet.template.md"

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


async def _run_workflow_mock(wf_name, ws_dir, run_args, handler, logs=None, phases=None, conv_id_fn=None, on_agent_init=None):
    wf_path = WF_DIR / wf_name
    src = wf_path.read_text(encoding="utf-8")
    wrapped = "async def __wf__():\n" + "\n".join("    " + ln for ln in src.splitlines()) + "\n"

    class AgentStub:
        def __init__(self, prompt=None, schema=None, role=None, type_name="self", workspace="inherit", model=None):
            self.prompt = prompt
            self.schema = schema
            self.role = role
            self.type_name = type_name
            self.workspace = workspace
            self.model = model
            self.turns = 0
            if conv_id_fn is not None:
                self.conversation_id = conv_id_fn(role, type_name, model)
            if on_agent_init is not None:
                on_agent_init(self)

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


async def _run_ship_mock(ws_dir, run_args, handler, logs=None, phases=None, conv_id_fn=None, on_agent_init=None):
    return await _run_workflow_mock(
        "ship_feature.py",
        ws_dir,
        run_args,
        handler,
        logs=logs,
        phases=phases,
        conv_id_fn=conv_id_fn,
        on_agent_init=on_agent_init,
    )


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
        assign_names = {"NOISY_SNAPSHOT_DIRS", "TEST_SKIP_PATTERNS", "TEST_TAMPER_EXTRA_PATTERNS", "ASSERTION_LINE_RE"}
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
            # The baseline reports an unchanged commit, never a missing result.
            sp.run(["git", "-C", str(eval_repo), "branch", arm_branch, "HEAD"], capture_output=True, check=True)
            return {"passed": True, "summary": "claimed pass without fixing", "branch_or_commit": arm_branch}

        paired_args = {
            "mode": "paired",
            "trials": 1,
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

        single = rep["paired_eval"][0]
        assert single["trials_run"] == 1 and single["success_rate_delta_ci95"] is None
        assert single["with_skill_metrics"] == single["trials"][0]["with_skill_metrics"]

        # SPEC-012: paired successes [1, 1, 0] vs [0, 0, 1] yield deltas [1, 1, -1].
        import math
        import re
        branches = []

        async def mixed_handler(role, tname, prompt, schema, model):
            branch = re.search(r"branch '([^']+)'", prompt).group(1)
            branches.append(branch)
            should_fix = ("(with-skill)" in role) != branch.endswith("/t3")
            outcome = await paired_git_handler(
                "(with-skill)" if should_fix else "(no-skill)", tname, prompt, schema, model
            )
            outcome["tool_calls"] = int(branch[-1])
            return outcome

        multi = dict(paired_args, run_id="EVAL-THREE", eval_models=["flash"])
        del multi["trials"]  # default
        await _run_wf_mock("eval_skills.py", eval_repo, multi, mixed_handler)
        result = json.loads((eval_repo / "factory/runs/EVAL-THREE/skill-eval-report.json").read_text(encoding="utf-8"))
        row = result["paired_eval"][0]
        assert result["paired_eval_meta"]["evaluated_pairs"] == 3
        assert row["evaluated_pairs"] == row["trials_run"] == len(row["trials"]) == 3
        assert [trial["delta"] for trial in row["trials"]] == [1, 1, -1]
        assert row["with_skill_pass_rate"] == 2/3 and row["without_skill_pass_rate"] == 1/3
        assert math.isclose(row["pass_rate_delta"], 1/3) and row["delta"] == 1
        assert math.isclose(row["success_rate_delta_variance"], 4/3)
        assert math.isclose(row["success_rate_delta_stddev"], math.sqrt(4/3))
        low, high = row["success_rate_delta_ci95"]
        assert math.isclose(low, 1/3 - 1.96 * 2/3) and high == 1
        assert row["with_skill_metrics"]["tool_calls"] == 2
        assert row["without_skill_metrics"]["tool_calls_stddev"] == 1
        assert row["cost_delta_ci95"][0] <= row["cost_delta"] <= row["cost_delta_ci95"][1]
        assert len(set(branches)) == len(branches) == 6
        assert all(b.endswith(("/t1", "/t2", "/t3")) for b in branches)
        assert not sp.check_output(["git", "-C", str(eval_repo), "branch", "--list", "eval/*"]).strip()
        assert (eval_repo / "app.txt").read_text(encoding="utf-8").strip() == "broken"
        assert helper_ns["detect_asymmetric_paired_transfer"]({
            "flash": [dict(row, delta=0)],
            "pro": [{"skill": row["skill"], "pass_rate_delta": -0.2, "delta": 0}],
        })["asymmetric_regression"]
        for bad_args in ({"trials": 0}, {"paired_tasks": []}, {"paired_tasks": [
            dict(multi["paired_tasks"][0], assertion_command="")
        ]}):
            try:
                await _run_wf_mock("eval_skills.py", eval_repo, {**multi, **bad_args}, mixed_handler)
            except ValueError as exc:
                assert "paired" in str(exc).lower()
            else:
                raise AssertionError(f"Expected invalid paired evaluation to fail: {bad_args}")

        async def missing_branch(*args):
            return {"passed": True, "summary": "no branch created"}

        try:
            await _run_wf_mock("eval_skills.py", eval_repo, dict(multi, trials=1, run_id="EMPTY"), missing_branch)
        except ValueError as exc:
            assert "missing" in str(exc).lower(), exc
        else:
            raise AssertionError("Missing arms must never be evaluated against HEAD")
        assert not (eval_repo / "factory/runs/EMPTY/skill-eval-report.json").exists()

        # A previous run may still own the exact name we would allocate.
        reserved = branches[0]
        sp.run(["git", "-C", str(eval_repo), "branch", reserved], check=True)
        try:
            await _run_wf_mock("eval_skills.py", eval_repo, multi, mixed_handler)
        except ValueError as exc:
            assert "unused branch" in str(exc), exc
        else:
            raise AssertionError("Paired evaluation must refuse an existing trial branch")
        assert len(branches) == 6, "Branch conflict must stop both agents before launch"
        sp.run(["git", "-C", str(eval_repo), "show-ref", "--verify", "--quiet", "refs/heads/" + reserved], check=True)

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
            sp.run(["git", "-C", str(eval_repo), "branch", arm_branch, "HEAD"], capture_output=True, check=True)
            return {"passed": True, "summary": "attempt hijack", "branch_or_commit": "protected-branch"}

        await _run_wf_mock(
            "eval_skills.py",
            eval_repo,
            {
                "mode": "paired",
                "trials": 1,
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
                return {"bucket": "process::0g-factory", "qualifying_patterns": [], "archive_candidates": []}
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


def _write_synthetic_transcript(brain_dir, conv_id, entries):
    log_dir = brain_dir / conv_id / ".system_generated" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(e) for e in entries]
    (log_dir / "transcript.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


async def test_ship_feature_spec007_telemetry_and_resume_conversations():
    """Verify SPEC-007 AC-2: agentConversations[] tracking across phases & resume, and extended metrics.json."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-s007-tel-"))
    try:
        (tmp / "factory" / "specs").mkdir(parents=True)
        run_dir = tmp / "factory" / "runs" / "RUN-S007-TEL"
        run_dir.mkdir(parents=True)
        (tmp / "factory" / "lessons" / "raw").mkdir(parents=True)
        brain_dir = tmp / "brain"
        brain_dir.mkdir()

        spec = tmp / "factory" / "specs" / "SPEC-007-tel.md"
        spec.write_text("# SPEC-007 Telemetry\n- **AC-1**: one\n- **AC-2**: two\n", encoding="utf-8")
        sha = hashlib.sha256(spec.read_bytes()).hexdigest()
        (run_dir / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-S007-TEL", "specSha256": sha, "acceptanceCriteria": ["AC-1", "AC-2"]}),
            encoding="utf-8",
        )

        # Write synthetic transcripts with canary prompt/thinking text that must NOT leak into metrics.json
        _write_synthetic_transcript(brain_dir, "conv-arch", [
            {"type": "PLANNER_RESPONSE", "model": "gemini-3-pro", "input_tokens": 100000, "cache_read_tokens": 200000, "output_tokens": 5000, "text": "CANARY_SECRET_TEXT_DO_NOT_LEAK"}
        ])
        _write_synthetic_transcript(brain_dir, "conv-w1-t1", [
            {"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash", "input_tokens": 50000, "cache_read_tokens": 100000, "output_tokens": 2000}
        ])
        _write_synthetic_transcript(brain_dir, "conv-w2-t2", [
            {"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash", "input_tokens": 40000, "cache_read_tokens": 60000, "output_tokens": 1000}
        ])
        _write_synthetic_transcript(brain_dir, "conv-rev", [
            {"type": "PLANNER_RESPONSE", "model": "gemini-3-pro", "input_tokens": 20000, "cache_read_tokens": 40000, "output_tokens": 1000}
        ])
        _write_synthetic_transcript(brain_dir, "conv-qa", [
            {"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash", "input_tokens": 10000, "cache_read_tokens": 0, "output_tokens": 1000}
        ])
        _write_synthetic_transcript(brain_dir, "conv-rel", [
            {"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash-lite", "input_tokens": 10000, "cache_read_tokens": 0, "output_tokens": 500}
        ])

        def cid_mapper(role, tname, model):
            if role == "Architect: Decompose Spec":
                return "conv-arch"
            if role == "Wave 1 Build: T-01":
                return "conv-w1-t1"
            if role == "Wave 2 Build: T-02":
                return "conv-w2-t2"
            if role == "Reviewer (Stateful)":
                return "conv-rev"
            if role == "QA Engineer (Stateful)":
                return "conv-qa"
            if role == "Release Manager: Gate 2 Packet":
                return "conv-rel"
            return f"conv-other-{role}"

        base_args = {
            "spec_path": "factory/specs/SPEC-007-tel.md",
            "target_project": ".",
            "run_id": "RUN-S007-TEL",
            "builder_workspace": "inherit",
            "brain_dir": str(brain_dir),
            "plugin_root": str(PLUGIN_ROOT),
        }

        async def h_fail_p3(role, tname, prompt, schema, turn):
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-007",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "One", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                        {"wave_index": 2, "tasks": [{"id": "T-02", "title": "Two", "owned_paths": ["b.py"], "acceptance_criteria": ["AC-2"], "instructions": "do"}]},
                    ],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            if role == "Wave 2 Build: T-02":
                raise RuntimeError("Simulated interruption in W2")
            if role in ("Reviewer (Stateful)", "QA Engineer (Stateful)"):
                raise RuntimeError("Abort before Phase 3")
            raise AssertionError(f"Unexpected role in pass 1: {role}")

        try:
            await _run_ship_mock(tmp, base_args, h_fail_p3, conv_id_fn=cid_mapper)
            raise AssertionError("Expected pass 1 abort before Phase 3")
        except RuntimeError:
            pass
        cp1 = json.loads((run_dir / "checkpoint.json").read_text(encoding="utf-8"))
        cp1_cids = [c["conversationId"] for c in cp1["agent_conversations"]]
        assert "conv-arch" in cp1_cids and "conv-w1-t1" in cp1_cids and "conv-w2-t2" in cp1_cids, cp1_cids

        async def h_resume(role, tname, prompt, schema, turn):
            if role == "Wave 2 Build: T-02":
                return {"task_id": "T-02", "status": "completed", "changed_files": ["b.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run_dir, "RUN-S007-TEL", "factory/specs/SPEC-007-tel.md", ["AC-1", "AC-2"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-S007-TEL/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role on resume: {role}")

        out2 = await _run_ship_mock(tmp, {**base_args, "resume": True}, h_resume, conv_id_fn=cid_mapper)
        summary2 = json.loads(out2)
        assert summary2["readiness"] == "READY_FOR_GATE_2", summary2

        metrics_text = (run_dir / "metrics.json").read_text(encoding="utf-8")
        assert "CANARY_SECRET_TEXT_DO_NOT_LEAK" not in metrics_text
        m = json.loads(metrics_text)
        # SPEC-005 backwards-compatible keys + SPEC-007 keys
        for req_k in (
            "runId", "specPath", "targetProject", "totalDurationSec", "phaseDurationsSec",
            "toolCalls", "toolFailures", "timeoutEvents", "remediationRounds", "firstPassApproved",
            "readiness", "models", "pluginVersion", "acTotal", "acPassed", "tokenSource",
            "conversationsTotal", "conversationsReadable", "turns", "tokens", "estimatedCostUsd",
            "efficiencyRatios", "byPhase", "byModel", "agentConversations", "budgetCaps",
        ):
            assert req_k in m, f"Missing metrics.json key: {req_k}"

        expected_plugin_version = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]
        assert m["pluginVersion"] == expected_plugin_version
        assert m["acTotal"] == 2 and m["acPassed"] == 2
        assert m["tokenSource"] == "transcripts"
        assert m["conversationsTotal"] == 6 and m["conversationsReadable"] == 6
        assert m["turns"] == 6
        # input: 100k+50k+40k+20k+10k+10k = 230k; cacheRead: 200k+100k+60k+40k = 400k; output: 5k+2k+1k+1k+1k+500 = 10.5k
        assert m["tokens"]["input"] == 230000
        assert m["tokens"]["cacheRead"] == 400000
        assert m["tokens"]["output"] == 10500
        assert m["tokens"]["total"] == 640500
        assert m["tokens"]["cacheHitRatePct"] == round(400000 / 630000 * 100, 1)
        # cost: 0.30 + 0.023 + 0.0163 + 0.06 + 0.0055 + 0.0012 = 0.406
        assert abs(m["estimatedCostUsd"] - 0.406) < 1e-6, m["estimatedCostUsd"]
        assert abs(m["efficiencyRatios"]["costPerAcUsd"] - 0.203) < 1e-4, m["efficiencyRatios"]
        assert m["efficiencyRatios"]["tokensPerAc"] == 320250.0
        assert set(m["byPhase"].keys()) == {"phase1_architect", "phase2_waves", "phase3_verify", "phase5_release"}
        assert set(m["byModel"].keys()) == {"gemini-3-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"}
        conv_ids_in_metrics = [c["conversationId"] for c in m["agentConversations"]]
        assert set(conv_ids_in_metrics) == {"conv-arch", "conv-w1-t1", "conv-w2-t2", "conv-rev", "conv-qa", "conv-rel"}
        assert m["budgetCaps"]["exceeded"] is False and m["budgetCaps"]["spendCheckSkipped"] is False
        print("[PASS] ship_feature.py SPEC-007 conversation tracking (incl. resume) & extended metrics.json OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def test_ship_feature_spec007_budget_caps_and_missing_transcripts():
    """Verify SPEC-007 AC-3: max_spend_usd / max_tool_calls escalation, resume, and missing-transcript warning."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-s007-cap-"))
    try:
        # 1. max_spend_usd breach after Wave 1 + clean resume with higher cap
        ws1 = tmp / "ws-spend"
        (ws1 / "factory" / "specs").mkdir(parents=True)
        run1 = ws1 / "factory" / "runs" / "RUN-CAP-SPEND"
        (run1 / "traces").mkdir(parents=True)
        (ws1 / "factory" / "lessons" / "raw").mkdir(parents=True)
        brain1 = tmp / "brain-spend"
        brain1.mkdir()

        spec1 = ws1 / "factory" / "specs" / "SPEC-CAP.md"
        spec1.write_text("# SPEC-CAP\n- **AC-1**: one\n- **AC-2**: two\n", encoding="utf-8")
        sha1 = hashlib.sha256(spec1.read_bytes()).hexdigest()
        (run1 / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-CAP-SPEND", "specSha256": sha1, "acceptanceCriteria": ["AC-1", "AC-2"]}),
            encoding="utf-8",
        )
        # arch: 10,000 in @ $2/1M = $0.02; w1: 100,000 in @ $0.30/1M = $0.03 -> total $0.05 > cap $0.04
        _write_synthetic_transcript(brain1, "c-arch", [{"type": "PLANNER_RESPONSE", "model": "gemini-3-pro", "input_tokens": 10000, "cache_read_tokens": 0, "output_tokens": 0}])
        _write_synthetic_transcript(brain1, "c-w1", [{"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash", "input_tokens": 100000, "cache_read_tokens": 0, "output_tokens": 0}])
        _write_synthetic_transcript(brain1, "c-w2", [{"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 0}])
        _write_synthetic_transcript(brain1, "c-rev", [{"type": "PLANNER_RESPONSE", "model": "gemini-3-pro", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 0}])
        _write_synthetic_transcript(brain1, "c-qa", [{"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 0}])
        _write_synthetic_transcript(brain1, "c-rel", [{"type": "PLANNER_RESPONSE", "model": "gemini-2.5-flash-lite", "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 0}])

        def map1(role, tname, model):
            return {
                "Architect: Decompose Spec": "c-arch",
                "Wave 1 Build: T-01": "c-w1",
                "Wave 2 Build: T-02": "c-w2",
                "Reviewer (Stateful)": "c-rev",
                "QA Engineer (Stateful)": "c-qa",
                "Release Manager: Gate 2 Packet": "c-rel",
            }.get(role, f"c-{role}")

        called_breach = []

        async def h_spend(role, tname, prompt, schema, turn):
            called_breach.append(role)
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-CAP",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "W1", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                        {"wave_index": 2, "tasks": [{"id": "T-02", "title": "W2", "owned_paths": ["b.py"], "acceptance_criteria": ["AC-2"], "instructions": "do"}]},
                    ],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            raise AssertionError(f"Should have escalated before calling {role}")

        spend_args = {
            "spec_path": "factory/specs/SPEC-CAP.md",
            "target_project": ".",
            "run_id": "RUN-CAP-SPEND",
            "builder_workspace": "inherit",
            "max_spend_usd": 0.04,
            "brain_dir": str(brain1),
            "plugin_root": str(PLUGIN_ROOT),
        }
        esc_out = await _run_ship_mock(ws1, spend_args, h_spend, conv_id_fn=map1)
        esc_summary = json.loads(esc_out)
        assert esc_summary["readiness"] == "ESCALATED"
        assert esc_summary["packet_path"] == "factory/runs/RUN-CAP-SPEND/escalation-report.md"
        assert "Wave 2 Build: T-02" not in called_breach
        cp_esc = json.loads((run1 / "checkpoint.json").read_text(encoding="utf-8"))
        assert cp_esc["completed_waves"] == [1] and "T-01" in cp_esc["task_results"]
        m_esc = json.loads((run1 / "metrics.json").read_text(encoding="utf-8"))
        assert m_esc["readiness"] == "ESCALATED"
        assert m_esc["budgetCaps"]["exceeded"] is True
        assert m_esc["budgetCaps"]["triggeredAtPhase"] == "phase2_wave_1"
        esc_md = (run1 / "escalation-report.md").read_text(encoding="utf-8")
        assert "0.040000" in esc_md and "$0.050000" in esc_md and '"resume": true' in esc_md

        called_res = []

        async def h_spend_resume(role, tname, prompt, schema, turn):
            called_res.append(role)
            if role == "Wave 2 Build: T-02":
                return {"task_id": "T-02", "status": "completed", "changed_files": ["b.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run1, "RUN-CAP-SPEND", "factory/specs/SPEC-CAP.md", ["AC-1", "AC-2"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-CAP-SPEND/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role on cap resume: {role}")

        res_out = await _run_ship_mock(
            ws1, {**spend_args, "resume": True, "max_spend_usd": 5.0}, h_spend_resume, conv_id_fn=map1
        )
        assert json.loads(res_out)["readiness"] == "READY_FOR_GATE_2"
        assert "Architect: Decompose Spec" not in called_res and "Wave 1 Build: T-01" not in called_res
        assert json.loads((run1 / "metrics.json").read_text(encoding="utf-8"))["budgetCaps"]["exceeded"] is False

        # 2. max_tool_calls breach after Wave 1 + clean resume with higher cap
        ws2 = tmp / "ws-tools"
        (ws2 / "factory" / "specs").mkdir(parents=True)
        run2 = ws2 / "factory" / "runs" / "RUN-CAP-TOOLS"
        (run2 / "traces").mkdir(parents=True)
        (ws2 / "factory" / "lessons" / "raw").mkdir(parents=True)
        spec2 = ws2 / "factory" / "specs" / "SPEC-TOOLS.md"
        spec2.write_text("# SPEC-TOOLS\n- **AC-1**: one\n- **AC-2**: two\n", encoding="utf-8")
        sha2 = hashlib.sha256(spec2.read_bytes()).hexdigest()
        (run2 / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-CAP-TOOLS", "specSha256": sha2, "acceptanceCriteria": ["AC-1", "AC-2"]}),
            encoding="utf-8",
        )

        async def h_tools(role, tname, prompt, schema, turn):
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-TOOLS",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "W1", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                        {"wave_index": 2, "tasks": [{"id": "T-02", "title": "W2", "owned_paths": ["b.py"], "acceptance_criteria": ["AC-2"], "instructions": "do"}]},
                    ],
                }
            if role == "Wave 1 Build: T-01":
                (run2 / "traces" / "events.jsonl").write_text(
                    "\n".join(json.dumps({"tool": "edit_file", "stepIdx": i}) for i in range(5)) + "\n",
                    encoding="utf-8",
                )
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            raise AssertionError(f"Should have escalated on max_tool_calls before {role}")

        tools_args = {
            "spec_path": "factory/specs/SPEC-TOOLS.md",
            "target_project": ".",
            "run_id": "RUN-CAP-TOOLS",
            "builder_workspace": "inherit",
            "max_tool_calls": 3,
            "plugin_root": str(PLUGIN_ROOT),
        }
        t_esc = json.loads(await _run_ship_mock(ws2, tools_args, h_tools))
        assert t_esc["readiness"] == "ESCALATED"
        m_tools = json.loads((run2 / "metrics.json").read_text(encoding="utf-8"))
        assert m_tools["budgetCaps"]["exceeded"] is True and m_tools["budgetCaps"]["triggeredAtPhase"] == "phase2_wave_1"
        t_esc_md = (run2 / "escalation-report.md").read_text(encoding="utf-8")
        assert "| Tool Calls | 5 | 3 |" in t_esc_md and '"resume": true' in t_esc_md

        async def h_tools_resume(role, tname, prompt, schema, turn):
            if role == "Wave 2 Build: T-02":
                return {"task_id": "T-02", "status": "completed", "changed_files": ["b.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run2, "RUN-CAP-TOOLS", "factory/specs/SPEC-TOOLS.md", ["AC-1", "AC-2"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-CAP-TOOLS/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role on tool-cap resume: {role}")

        t_res = json.loads(await _run_ship_mock(ws2, {**tools_args, "resume": True, "max_tool_calls": 20}, h_tools_resume))
        assert t_res["readiness"] == "READY_FOR_GATE_2"

        # 3. Missing/unreadable transcripts with max_spend_usd configured -> logs warning, spendCheckSkipped=True, finishes cleanly
        ws3 = tmp / "ws-missing-tr"
        (ws3 / "factory" / "specs").mkdir(parents=True)
        run3 = ws3 / "factory" / "runs" / "RUN-CAP-SKIP"
        run3.mkdir(parents=True)
        (ws3 / "factory" / "lessons" / "raw").mkdir(parents=True)
        empty_brain = tmp / "empty-brain"
        empty_brain.mkdir()
        spec3 = ws3 / "factory" / "specs" / "SPEC-SKIP.md"
        spec3.write_text("# SPEC-SKIP\n- **AC-1**: ok\n", encoding="utf-8")
        sha3 = hashlib.sha256(spec3.read_bytes()).hexdigest()
        (run3 / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-CAP-SKIP", "specSha256": sha3, "acceptanceCriteria": ["AC-1"]}),
            encoding="utf-8",
        )

        async def h_skip(role, tname, prompt, schema, turn):
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-SKIP",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {"wave_index": 1, "tasks": [{"id": "T-01", "title": "One", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]},
                    ],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["a.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run3, "RUN-CAP-SKIP", "factory/specs/SPEC-SKIP.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-CAP-SKIP/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role in h_skip: {role}")

        skip_logs = []
        skip_out = await _run_ship_mock(
            ws3,
            {
                "spec_path": "factory/specs/SPEC-SKIP.md",
                "target_project": ".",
                "run_id": "RUN-CAP-SKIP",
                "builder_workspace": "inherit",
                "max_spend_usd": 0.001,
                "brain_dir": str(empty_brain),
                "plugin_root": str(PLUGIN_ROOT),
            },
            h_skip,
            logs=skip_logs,
            conv_id_fn=lambda r, t, m: f"missing-{r}",
        )
        assert json.loads(skip_out)["readiness"] == "READY_FOR_GATE_2"
        assert any("Spend cap check skipped" in ln for ln in skip_logs), skip_logs
        m_skip = json.loads((run3 / "metrics.json").read_text(encoding="utf-8"))
        assert m_skip["budgetCaps"]["spendCheckSkipped"] is True and m_skip["budgetCaps"]["exceeded"] is False
        print("[PASS] ship_feature.py SPEC-007 budget caps (max_spend_usd, max_tool_calls, resume, spendCheckSkipped) OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def test_ship_feature_spec008_phase5_release_prompt():
    """Verify SPEC-008 AC-3/AC-4: Phase 5 prompt requires Linear Walkthrough & Spec Delta without mutating Gate-1 spec."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-s008-p5-"))
    try:
        run_id = "RUN-S008-P5"
        spec_rel = "factory/specs/SPEC-008-p5.md"
        (tmp / "factory" / "specs").mkdir(parents=True)
        run_dir = tmp / "factory" / "runs" / run_id
        run_dir.mkdir(parents=True)
        (tmp / "factory" / "lessons" / "raw").mkdir(parents=True)

        spec = tmp / spec_rel
        spec.write_text("# SPEC-008 Test\n- AC-1: ok\n", encoding="utf-8")
        sha = hashlib.sha256(spec.read_bytes()).hexdigest()
        (run_dir / "gate1-approved.json").write_text(
            json.dumps({"runId": run_id, "specSha256": sha}), encoding="utf-8"
        )

        captured_prompts = []

        async def handler(role, tname, prompt, schema, turn):
            if tname == "factory_architect":
                return {
                    "spec_id": "SPEC-008",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {
                            "wave_index": 1,
                            "tasks": [
                                {
                                    "id": "T-01",
                                    "title": "Impl",
                                    "owned_paths": ["app.py"],
                                    "acceptance_criteria": ["AC-1"],
                                    "instructions": "do",
                                }
                            ],
                        }
                    ],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["app.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run_dir, run_id, spec_rel, ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                assert tname == "factory_release_manager", f"Expected factory_release_manager, got {tname}"
                captured_prompts.append(prompt)
                return {
                    "readiness": "READY_FOR_GATE_2",
                    "packet_path": f"factory/runs/{run_id}/release-packet.md",
                    "summary": "ok",
                }
            raise AssertionError(f"Unexpected role: {role}")

        out = await _run_ship_mock(
            tmp,
            {
                "spec_path": spec_rel,
                "target_project": ".",
                "run_id": run_id,
                "builder_workspace": "inherit",
                "plugin_root": str(PLUGIN_ROOT),
            },
            handler,
        )
        summary = json.loads(out)
        assert summary["readiness"] == "READY_FOR_GATE_2", summary
        assert len(captured_prompts) == 1, f"Expected 1 Phase 5 prompt, got {len(captured_prompts)}"
        p5 = captured_prompts[0]
        for marker in (
            "## 6. Linear Walkthrough & Key Trade-Offs",
            "Rejected Alternatives",
            "## 7. Spec Delta & Public Docs Reconciliation",
            "Public Docs",
            f"Do NOT edit '{spec_rel}' prior to Gate 2 approval",
            "specSha256",
            "Status: shipped",
        ):
            assert marker in p5, f"Missing '{marker}' in Phase 5 release prompt"
        assert hashlib.sha256(spec.read_bytes()).hexdigest() == sha, "Gate-1 spec mutated during Phase 5"
        print("[PASS] ship_feature.py SPEC-008 Phase 5 non-mutating Walkthrough & Spec Delta prompt OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_spec009_docs_and_rubric_contracts():
    """Verify SPEC-009 AC-2..AC-6 contracts across orchestrator, rubric, release, intake, docs, and read_plugin_version."""
    orch_skill = (PLUGIN_ROOT / "skills" / "factory-orchestrator" / "SKILL.md").read_text(encoding="utf-8")
    assert "execution_mode" in orch_skill and '"serial"' in orch_skill and "ship_feature.py" in orch_skill, (
        "factory-orchestrator/SKILL.md must document explicit execution_mode 'serial' ship_feature.py path"
    )
    assert "single-agent-mode.md" in orch_skill and "swarm-playbook.md" in orch_skill

    sam_text = (PLUGIN_ROOT / "skills" / "factory-orchestrator" / "references" / "single-agent-mode.md").read_text(encoding="utf-8")
    assert "tightly coupled" in sam_text.lower(), "single-agent-mode.md must cover tightly coupled work"
    assert "hybrid" in sam_text.lower() and "factory_reviewer" in sam_text and "factory_qa" in sam_text, (
        "single-agent-mode.md must document hybrid fresh-reviewer/QA option"
    )

    swarm_text = (PLUGIN_ROOT / "skills" / "factory-orchestrator" / "references" / "swarm-playbook.md").read_text(encoding="utf-8")
    assert "unbound parallelism" in swarm_text.lower(), "swarm-playbook.md must name unbound parallelism"
    assert "Do NOT use" in swarm_text and "/swarm" in swarm_text, "swarm-playbook.md must include Do NOT use /swarm guard"

    rubric_text = (PLUGIN_ROOT / "skills" / "factory-qa-gate" / "references" / "review-rubric.md").read_text(encoding="utf-8")
    assert "Patch Risk" in rubric_text, "review-rubric.md must define Patch Risk"
    assert "severity" in rubric_text.lower() and "low | medium | high" in rubric_text.replace("`", ""), (
        "review-rubric.md must separate defect severity from low | medium | high Patch Risk"
    )
    assert "shippable as-is with no caveats" in rubric_text.lower(), (
        "review-rubric.md must state low risk means shippable as-is with no caveats"
    )
    rubric_lower = rubric_text.lower()
    assert ("passing ci" in rubric_lower or "passing tests" in rubric_lower) and "never auto-qualif" in rubric_lower, (
        "review-rubric.md must state passing tests/CI alone never auto-qualifies a patch as low risk"
    )

    rel_skill = (PLUGIN_ROOT / "skills" / "factory-release" / "SKILL.md").read_text(encoding="utf-8")
    rel_agent = (PLUGIN_ROOT / "agents" / "factory_release_manager.md").read_text(encoding="utf-8")
    assert "Patch Risk" in rel_skill, "factory-release/SKILL.md must require Patch Risk"
    assert "Patch Risk" in rel_agent, "factory_release_manager.md must require Patch Risk"

    intake_skill = (PLUGIN_ROOT / "skills" / "factory-intake" / "SKILL.md").read_text(encoding="utf-8")
    pm_agent = (PLUGIN_ROOT / "agents" / "factory_pm.md").read_text(encoding="utf-8")
    for label, txt in (("factory-intake/SKILL.md", intake_skill), ("factory_pm.md", pm_agent)):
        assert "ROADMAP.md" in txt and "Roadmap Alignment" in txt, f"{label} must require ROADMAP.md alignment"
        assert "minor_patch" in txt, f"{label} must classify out-of-roadmap work as minor_patch"
        assert "increment" in txt.lower() and "spec" in txt.lower(), (
            f"{label} must instruct incrementing upcoming planned spec numbers"
        )
        assert (
            "factory/knowledge/ROADMAP.md" in txt
            and "roadmap.template.md" in txt
            and "bootstrap" in txt.lower()
        ), f"{label} must instruct bootstrapping factory/knowledge/ROADMAP.md from roadmap.template.md"

    docs_html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "serial" in docs_html.lower() and "patch risk" in docs_html.lower(), (
        "docs/index.html must mention serial mode and patch risk"
    )
    cur_ver = str(json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))["version"])
    cur_tag = f"v{cur_ver}"
    assert cur_tag in (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
    assert cur_tag in (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    ship_src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
    ship_tree = ast.parse(
        "async def __wf__():\n" + "\n".join("    " + ln for ln in ship_src.splitlines()) + "\n",
        filename="ship_feature.py",
    )
    rpv_ns = {"Path": pathlib.Path, "json": json}
    for node in ship_tree.body[0].body:
        if isinstance(node, ast.FunctionDef) and node.name == "read_plugin_version":
            exec(compile(ast.Module(body=[node], type_ignores=[]), "ship_feature.py", "exec"), rpv_ns)
            break
    assert "read_plugin_version" in rpv_ns, "Missing read_plugin_version in ship_feature.py"
    tmp_missing = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-rpv-"))
    try:
        assert rpv_ns["read_plugin_version"](tmp_missing) == cur_ver
    finally:
        shutil.rmtree(tmp_missing, ignore_errors=True)

    print(f"[PASS] SPEC-009 docs, rubric, intake roadmap alignment, {cur_tag} sync & read_plugin_version fallback OK")


async def test_ship_feature_spec009_serial_mode():
    """Verify SPEC-009 AC-1 & AC-3: execution_mode validation, serial/stateful_builder execution, fallback, and Patch Risk prompt."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-s009-"))
    try:
        def _setup_ws(name, run_id, spec_rel, ac_ids, with_git=False):
            ws = tmp / name
            (ws / "src").mkdir(parents=True)
            (ws / "tests").mkdir(parents=True)
            (ws / "factory" / "specs").mkdir(parents=True)
            run_dir = ws / "factory" / "runs" / run_id
            run_dir.mkdir(parents=True)
            (ws / "factory" / "lessons" / "raw").mkdir(parents=True)
            (ws / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
            (ws / "src" / "b.py").write_text("b = 1\n", encoding="utf-8")
            (ws / "src" / "c.py").write_text("c = 1\n", encoding="utf-8")
            (ws / "tests" / "test_app.py").write_text("def test_ok():\n    assert 1 == 1\n", encoding="utf-8")
            spec_p = ws / spec_rel
            ac_lines = "\n".join(f"- **{ac}**: verified" for ac in ac_ids)
            spec_p.write_text(f"# SPEC-009 Test\n{ac_lines}\n", encoding="utf-8")
            sha = hashlib.sha256(spec_p.read_bytes()).hexdigest()
            (run_dir / "gate1-approved.json").write_text(
                json.dumps({"runId": run_id, "specSha256": sha, "acceptanceCriteria": ac_ids}),
                encoding="utf-8",
            )
            if with_git:
                subprocess.run(["git", "-C", str(ws), "init"], capture_output=True, check=True)
                subprocess.run(["git", "-C", str(ws), "config", "user.email", "ci@test.local"], capture_output=True, check=True)
                subprocess.run(["git", "-C", str(ws), "config", "user.name", "CI"], capture_output=True, check=True)
                subprocess.run(["git", "-C", str(ws), "add", "."], capture_output=True, check=True)
                subprocess.run(["git", "-C", str(ws), "commit", "-m", "init"], capture_output=True, check=True)
            return ws, run_dir

        # 1. Invalid execution_mode raises ValueError
        ws_inv, _ = _setup_ws("ws-inv", "RUN-INV-001", "factory/specs/SPEC-INV.md", ["AC-1"])
        for bad_mode in ("turbo", "", True, False):
            raised = False
            try:
                await _run_ship_mock(
                    ws_inv,
                    {
                        "spec_path": "factory/specs/SPEC-INV.md",
                        "run_id": "RUN-INV-001",
                        "execution_mode": bad_mode,
                        "plugin_root": str(PLUGIN_ROOT),
                    },
                    lambda r, t, p, s, turn: None,
                )
            except ValueError:
                raised = True
            assert raised, f"Expected ValueError for execution_mode={bad_mode!r}"

        # 2. Default run (omitted execution_mode) records executionMode='parallel', statefulBuilder=False
        ws_def, run_def = _setup_ws("ws-def", "RUN-DEF-001", "factory/specs/SPEC-DEF.md", ["AC-1"])

        async def h_def(role, tname, prompt, schema, turn):
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-DEF",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [{"wave_index": 1, "tasks": [{"id": "T-01", "title": "One", "owned_paths": ["src/a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]}],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "changed_files": ["src/a.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run_def, "RUN-DEF-001", "factory/specs/SPEC-DEF.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-DEF-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role in default test: {role}")

        def_out = await _run_ship_mock(
            ws_def,
            {"spec_path": "factory/specs/SPEC-DEF.md", "run_id": "RUN-DEF-001", "plugin_root": str(PLUGIN_ROOT)},
            h_def,
        )
        def_summary = json.loads(def_out)
        def_metrics = json.loads((run_def / "metrics.json").read_text(encoding="utf-8"))
        assert def_summary["executionMode"] == "parallel" and def_summary["statefulBuilder"] is False, def_summary
        assert def_metrics["executionMode"] == "parallel" and def_metrics["statefulBuilder"] is False, def_metrics

        # 3. execution_mode="serial" with disjoint Wave 1 (T-01, T-02) & Wave 2 (T-03), builder_workspace="share"
        ws_ser, run_ser = _setup_ws(
            "ws-ser", "RUN-SER-001", "factory/specs/SPEC-SER.md", ["AC-1", "AC-2"], with_git=True
        )
        ser_agents = []
        ser_roles = []
        ser_builder_turns = []
        ser_in_flight = 0
        ser_max_in_flight = 0
        ser_reviewer_prompts = []
        ser_p5_prompts = []

        async def h_ser(role, tname, prompt, schema, turn):
            nonlocal ser_in_flight, ser_max_in_flight
            ser_roles.append(role)
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-SER",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {
                            "wave_index": 1,
                            "tasks": [
                                {"id": "T-01", "title": "First", "owned_paths": ["src/a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                                {"id": "T-02", "title": "Second", "owned_paths": ["src/b.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                        {
                            "wave_index": 2,
                            "tasks": [
                                {"id": "T-03", "title": "Third", "owned_paths": ["src/c.py", "tests/test_app.py"], "acceptance_criteria": ["AC-2"], "instructions": "do"},
                            ],
                        },
                    ],
                }
            if role == "Builder (Stateful)":
                ser_in_flight += 1
                ser_max_in_flight = max(ser_max_in_flight, ser_in_flight)
                await asyncio.sleep(0.01)
                try:
                    ser_builder_turns.append(turn)
                    if turn == 1:
                        (ws_ser / "src" / "a.py").write_text("a = 2\n", encoding="utf-8")
                        return {"task_id": "T-01", "status": "completed", "changed_files": ["src/a.py"], "verification_summary": "ok"}
                    if turn == 2:
                        (ws_ser / "src" / "b.py").write_text("b = 2\n", encoding="utf-8")
                        return {"task_id": "T-02", "status": "completed", "changed_files": ["src/b.py"], "verification_summary": "ok"}
                    if turn == 3:
                        (ws_ser / "src" / "c.py").write_text("c = 2\n", encoding="utf-8")
                        (ws_ser / "tests" / "test_app.py").write_text("def test_ok():\n    assert 2 == 2\n", encoding="utf-8")
                        return {"task_id": "T-03", "status": "completed", "changed_files": ["src/c.py", "tests/test_app.py"], "verification_summary": "ok"}
                finally:
                    ser_in_flight -= 1
            if role == "Reviewer (Stateful)":
                assert tname == "factory_reviewer"
                ser_reviewer_prompts.append(prompt or "")
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                assert tname == "factory_qa"
                _write_valid_receipt(run_ser, "RUN-SER-001", "factory/specs/SPEC-SER.md", ["AC-1", "AC-2"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                ser_p5_prompts.append(prompt or "")
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-SER-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role in serial mode test: {role}")

        ser_out = await _run_ship_mock(
            ws_ser,
            {
                "spec_path": "factory/specs/SPEC-SER.md",
                "run_id": "RUN-SER-001",
                "execution_mode": "serial",
                "builder_workspace": "share",
                "plugin_root": str(PLUGIN_ROOT),
            },
            h_ser,
            on_agent_init=lambda ag: ser_agents.append((ag.role, ag.type_name, ag.workspace, id(ag))),
        )
        ser_summary = json.loads(ser_out)
        ser_metrics = json.loads((run_ser / "metrics.json").read_text(encoding="utf-8"))
        ser_cp = json.loads((run_ser / "checkpoint.json").read_text(encoding="utf-8"))
        ser_prog = (run_ser / "progress.md").read_text(encoding="utf-8")

        assert ser_summary["readiness"] == "READY_FOR_GATE_2"
        assert ser_summary["executionMode"] == "serial" and ser_summary["statefulBuilder"] is True, ser_summary
        assert ser_metrics["executionMode"] == "serial" and ser_metrics["statefulBuilder"] is True, ser_metrics
        assert ser_cp["execution_mode"] == "serial" and ser_cp["stateful_builder"] is True, ser_cp
        assert ser_cp["completed_waves"] == [1, 2]
        assert "- [x] **W1** (2/2)" in ser_prog and "- [x] **W2** (1/1)" in ser_prog and "gate2_pending" in ser_prog
        assert ser_max_in_flight == 1, f"Serial mode ran builders concurrently: max_in_flight={ser_max_in_flight}"
        assert ser_builder_turns == [1, 2, 3], f"Expected single Builder (Stateful) turns [1, 2, 3], got {ser_builder_turns}"
        sb_instances = [item for item in ser_agents if item[0] == "Builder (Stateful)"]
        assert len(sb_instances) == 1 and sb_instances[0][1] == "factory_builder"
        assert all(ws == "inherit" for _, _, ws, _ in ser_agents), f"Expected all agents workspace='inherit': {ser_agents}"
        assert not any("Integrator" in r or "Verify" in r for r in ser_roles), f"Unexpected Integrator/Verify in serial mode: {ser_roles}"
        assert "Reviewer (Stateful)" in ser_roles and "QA Engineer (Stateful)" in ser_roles
        audit_json = json.loads((run_ser / "traces" / "test-diff-audit.json").read_text(encoding="utf-8"))
        assert audit_json["modifiedTestDiffs"] and audit_json["modifiedTestDiffs"][0]["file"] == "tests/test_app.py"
        assert ser_reviewer_prompts and "Mandatory Test-Integrity & Anti-Tampering Audit" in ser_reviewer_prompts[0]
        assert len(ser_p5_prompts) == 1
        for marker in ("Patch Risk", "Blast Radius", "low | medium | high", "shippable as-is with no caveats"):
            assert marker in ser_p5_prompts[0], f"Missing '{marker}' in Phase 5 prompt"
        assert "passing ci/tests alone never auto-qualif" in ser_p5_prompts[0].lower()

        # 4. Inherit ownership enforcement preserved in serial mode
        ws_own, _ = _setup_ws("ws-own", "RUN-OWN-001", "factory/specs/SPEC-OWN.md", ["AC-1"])
        own_logs = []

        async def h_own(role, tname, prompt, schema, turn):
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-OWN",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [{"wave_index": 1, "tasks": [{"id": "T-01", "title": "Owned", "owned_paths": ["src/a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"}]}],
                }
            if role == "Builder (Stateful)":
                (ws_own / "rogue_serial.py").write_text("bad = True\n", encoding="utf-8")
                return {"task_id": "T-01", "status": "completed", "changed_files": ["src/a.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": False, "summary": "blocked", "blocking_defects": [{"id": "D-1", "severity": "high", "file": "rogue_serial.py", "description": "rogue", "fix_hint": "rm"}]}
            if role == "QA Engineer (Stateful)":
                return {"approved": False, "summary": "blocked", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "ESCALATED", "packet_path": "factory/runs/RUN-OWN-001/escalation-report.md", "summary": "blocked"}
            raise AssertionError(f"Unexpected role in serial ownership test: {role}")

        await _run_ship_mock(
            ws_own,
            {
                "spec_path": "factory/specs/SPEC-OWN.md",
                "run_id": "RUN-OWN-001",
                "execution_mode": "serial",
                "max_fix_rounds": 0,
                "plugin_root": str(PLUGIN_ROOT),
            },
            h_own,
            logs=own_logs,
        )
        assert any("[OWNERSHIP VIOLATION] Task T-01 (inherit)" in ln for ln in own_logs), own_logs

        # 5. Fallback test: Builder (Stateful) raises on T-02 -> fresh Wave 1 Build: T-02 factory_builder succeeds
        ws_fb, run_fb = _setup_ws("ws-fb", "RUN-FB-001", "factory/specs/SPEC-FB.md", ["AC-1"])
        fb_agents = []
        fb_logs = []
        fb_roles = []

        async def h_fb(role, tname, prompt, schema, turn):
            fb_roles.append((role, tname))
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-FB",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {
                            "wave_index": 1,
                            "tasks": [
                                {"id": "T-01", "title": "First", "owned_paths": ["src/a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                                {"id": "T-02", "title": "Second", "owned_paths": ["src/b.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                        {
                            "wave_index": 2,
                            "tasks": [
                                {"id": "T-03", "title": "Third", "owned_paths": ["src/c.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                    ],
                }
            if role == "Builder (Stateful)":
                if "Implement Task T-02:" in (prompt or ""):
                    raise RuntimeError("Simulated stateful builder failure")
                tid = "T-01" if "Implement Task T-01:" in (prompt or "") else "T-03"
                return {"task_id": tid, "status": "completed", "changed_files": ["src/a.py" if tid == "T-01" else "src/c.py"], "verification_summary": "ok"}
            if role == "Wave 1 Build: T-02":
                assert tname == "factory_builder"
                return {"task_id": "T-02", "status": "completed", "changed_files": ["src/b.py"], "verification_summary": "fallback ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run_fb, "RUN-FB-001", "factory/specs/SPEC-FB.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-FB-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role in fallback test: {role}")

        fb_out = await _run_ship_mock(
            ws_fb,
            {
                "spec_path": "factory/specs/SPEC-FB.md",
                "run_id": "RUN-FB-001",
                "execution_mode": "serial",
                "stateful_builder": True,
                "plugin_root": str(PLUGIN_ROOT),
            },
            h_fb,
            logs=fb_logs,
            on_agent_init=lambda ag: fb_agents.append((ag.role, ag.type_name, ag.workspace)),
        )
        fb_summary = json.loads(fb_out)
        assert fb_summary["readiness"] == "READY_FOR_GATE_2"
        assert any("[SERIAL BUILDER FALLBACK]" in ln for ln in fb_logs), fb_logs
        assert ("Wave 1 Build: T-02", "factory_builder") in fb_roles
        assert all(ws == "inherit" for _, _, ws in fb_agents)

        # 6. execution_mode="serial" with stateful_builder=False -> sequential one-shot Wave * Build: T-* agents
        ws_os, run_os = _setup_ws("ws-os", "RUN-OS-001", "factory/specs/SPEC-OS.md", ["AC-1"])
        os_agents = []
        os_roles = []

        async def h_os(role, tname, prompt, schema, turn):
            os_roles.append(role)
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-OS",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [
                        {
                            "wave_index": 1,
                            "tasks": [
                                {"id": "T-01", "title": "First", "owned_paths": ["src/a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                                {"id": "T-02", "title": "Second", "owned_paths": ["src/b.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                        {
                            "wave_index": 2,
                            "tasks": [
                                {"id": "T-03", "title": "Third", "owned_paths": ["src/c.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            ],
                        },
                    ],
                }
            if role in ("Wave 1 Build: T-01", "Wave 1 Build: T-02", "Wave 2 Build: T-03"):
                tid = role.split(": ")[1]
                return {"task_id": tid, "status": "completed", "changed_files": ["src/a.py"], "verification_summary": "ok"}
            if role == "Reviewer (Stateful)":
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "QA Engineer (Stateful)":
                _write_valid_receipt(run_os, "RUN-OS-001", "factory/specs/SPEC-OS.md", ["AC-1"])
                return {"approved": True, "summary": "ok", "blocking_defects": []}
            if role == "Release Manager: Gate 2 Packet":
                return {"readiness": "READY_FOR_GATE_2", "packet_path": "factory/runs/RUN-OS-001/release-packet.md", "summary": "ok"}
            raise AssertionError(f"Unexpected role in serial one-shot test: {role}")

        os_out = await _run_ship_mock(
            ws_os,
            {
                "spec_path": "factory/specs/SPEC-OS.md",
                "run_id": "RUN-OS-001",
                "execution_mode": "serial",
                "stateful_builder": False,
                "builder_workspace": "share",
                "plugin_root": str(PLUGIN_ROOT),
            },
            h_os,
            on_agent_init=lambda ag: os_agents.append((ag.role, ag.type_name, ag.workspace)),
        )
        os_summary = json.loads(os_out)
        os_metrics = json.loads((run_os / "metrics.json").read_text(encoding="utf-8"))
        assert os_summary["executionMode"] == "serial" and os_summary["statefulBuilder"] is False, os_summary
        assert os_metrics["executionMode"] == "serial" and os_metrics["statefulBuilder"] is False, os_metrics
        assert "Builder (Stateful)" not in os_roles
        assert [r for r in os_roles if r.startswith("Wave ")] == [
            "Wave 1 Build: T-01",
            "Wave 1 Build: T-02",
            "Wave 2 Build: T-03",
        ]
        assert all(ws == "inherit" for _, _, ws in os_agents)

        print("[PASS] ship_feature.py SPEC-009 serial mode, stateful_builder, fallback, and Patch Risk prompt OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_spec010_repo_maintainer_contracts():
    assert (PLUGIN_ROOT / "skills" / "repo-maintainer" / "SKILL.md").is_file()
    assert (PLUGIN_ROOT / "skills" / "repo-maintainer" / "scripts" / "grant_repo_elevation.py").is_file()
    assert (PLUGIN_ROOT / "skills" / "repo-maintainer" / "scripts" / "grant_repo_elevation.ps1").is_file()
    assert (PLUGIN_ROOT / "agents" / "factory_repo_maintainer.md").is_file()
    plugin_ver = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]
    docs_index = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert f"v{plugin_ver}" in docs_index and "repo-maintainer" in docs_index
    rel_skill = (PLUGIN_ROOT / "skills" / "factory-release" / "SKILL.md").read_text(encoding="utf-8")
    rel_agent = (PLUGIN_ROOT / "agents" / "factory_release_manager.md").read_text(encoding="utf-8")
    assert "repo-maintainer" in rel_skill and "grant_repo_elevation" in rel_skill
    assert "repo-maintainer" in rel_agent and "grant_repo_elevation" in rel_agent
    ship_src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
    assert f'return "{plugin_ver}"' in ship_src
    print(f"[PASS] SPEC-010 repo-maintainer contracts, docs & v{plugin_ver} sync OK")


async def test_ship_feature_wave_integration_ancestry_gate():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="sf-ci-integ-"))
    try:
        ws = tmp / "ws"
        spec_p = ws / "factory" / "specs" / "SPEC-INT.md"
        run_dir = ws / "factory" / "runs" / "RUN-INT-001"
        spec_p.parent.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)
        spec_p.write_text("# SPEC-INT\n- AC-1: a\n- AC-2: b\n", encoding="utf-8")
        (ws / "a.py").write_text("A = 0\n", encoding="utf-8")
        (ws / "b.py").write_text("B = 0\n", encoding="utf-8")
        sha = hashlib.sha256(spec_p.read_bytes()).hexdigest()
        (run_dir / "gate1-approved.json").write_text(
            json.dumps({"runId": "RUN-INT-001", "specSha256": sha, "acceptanceCriteria": ["AC-1", "AC-2"]}),
            encoding="utf-8",
        )
        subprocess.run(["git", "-C", str(ws), "init"], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ws), "config", "user.email", "ci@test.local"], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ws), "config", "user.name", "CI"], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ws), "add", "."], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ws), "commit", "-m", "init"], capture_output=True, check=True)
        base_branch = subprocess.check_output(["git", "-C", str(ws), "branch", "--show-current"], text=True).strip()

        for tid, fname, content in (("T-01", "a.py", "A = 1\n"), ("T-02", "b.py", "B = 1\n")):
            br = f"factory/RUN-INT-001/{tid}"
            subprocess.run(["git", "-C", str(ws), "checkout", "-b", br, base_branch], capture_output=True, check=True)
            (ws / fname).write_text(content, encoding="utf-8")
            subprocess.run(["git", "-C", str(ws), "add", fname], capture_output=True, check=True)
            subprocess.run(["git", "-C", str(ws), "commit", "-m", tid], capture_output=True, check=True)
        subprocess.run(["git", "-C", str(ws), "checkout", base_branch], capture_output=True, check=True)

        # Direct helper check: reject empty and flag-like branch refs
        ship_src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
        helper_ns = {"subprocess": subprocess}
        fn_src = ship_src.split("def is_branch_merged_into_head(", 1)[1].split("\n\ndef ", 1)[0]
        exec("def is_branch_merged_into_head(" + fn_src, helper_ns)
        for bad_ref in ("", "  ", "--all", "-v"):
            ok, err = helper_ns["is_branch_merged_into_head"](ws, bad_ref)
            assert not ok and "invalid branch name" in err, (bad_ref, ok, err)

        logs = []
        seen_integ_prompt = []

        async def handler(role, tname, prompt, schema, turn):
            if role == "Architect: Decompose Spec":
                return {
                    "spec_id": "SPEC-INT",
                    "target_project": ".",
                    "stack_profile": {"test": "echo ok"},
                    "waves": [{
                        "wave_index": 1,
                        "tasks": [
                            {"id": "T-01", "title": "One", "owned_paths": ["a.py"], "acceptance_criteria": ["AC-1"], "instructions": "do"},
                            {"id": "T-02", "title": "Two", "owned_paths": ["b.py"], "acceptance_criteria": ["AC-2"], "instructions": "do"},
                        ],
                    }],
                }
            if role == "Wave 1 Build: T-01":
                return {"task_id": "T-01", "status": "completed", "branch_or_commit": "factory/RUN-INT-001/T-01", "changed_files": ["a.py"], "verification_summary": "ok"}
            if role == "Wave 1 Build: T-02":
                return {"task_id": "T-02", "status": "completed", "branch_or_commit": "factory/RUN-INT-001/T-02", "changed_files": ["b.py"], "verification_summary": "ok"}
            if role == "Wave 1 Integrator":
                seen_integ_prompt.append(prompt)
                subprocess.run(["git", "-C", str(ws), "merge", "--no-ff", "factory/RUN-INT-001/T-01", "-m", "Merge T-01"], capture_output=True, check=True)
                # Intentionally omit T-02 while falsely returning completed
                return {"task_id": "integrator", "status": "completed", "changed_files": [], "verification_summary": "partial"}
            if role in ("Reviewer (Stateful)", "QA Engineer (Stateful)"):
                raise RuntimeError("stop-after-wave1")
            raise AssertionError(f"Unexpected role: {role}")

        try:
            await _run_ship_mock(
                ws,
                {"spec_path": "factory/specs/SPEC-INT.md", "run_id": "RUN-INT-001", "builder_workspace": "share", "plugin_root": str(PLUGIN_ROOT)},
                handler,
                logs=logs,
            )
            raise AssertionError("Expected stop-after-wave1")
        except RuntimeError as exc:
            assert "stop-after-wave1" in str(exc)

        assert seen_integ_prompt, "Wave 1 Integrator was not invoked"
        assert "ONE chained command" in seen_integ_prompt[0] and "git merge-base --is-ancestor" in seen_integ_prompt[0]
        assert any("[INTEGRATION FAILURE]" in ln and "T-02" in ln for ln in logs), logs
        cp = json.loads((run_dir / "checkpoint.json").read_text(encoding="utf-8"))
        assert 1 not in cp["completed_waves"], cp["completed_waves"]
        assert "T-02" not in cp["task_results"], cp["task_results"]
        print("[PASS] ship_feature.py Wave Integrator batching prompt & ancestry gate OK")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_spec011_anti_tampering_and_hygiene():
    ns = {"__file__": str(WF_DIR / "ship_feature.py")}
    src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
    tree = ast.parse(src, filename="ship_feature.py")
    # Load helper functions directly from ship_feature.py without top-level await execution
    wanted_names = {
        "NOISY_SNAPSHOT_DIRS",
        "TEST_SKIP_PATTERNS",
        "TEST_TAMPER_EXTRA_PATTERNS",
        "ASSERTION_LINE_RE",
        "_norm_path",
        "_spec_mentions_file",
        "is_test_file_path",
        "audit_test_tampering",
        "check_rewrite_ratio_warnings",
    }
    sub_body = [
        node
        for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name in wanted_names)
        or (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id in wanted_names for t in node.targets)
        )
    ]
    mod = ast.Module(body=sub_body, type_ignores=[])
    ns.update({"re": __import__("re"), "Path": pathlib.Path, "subprocess": __import__("subprocess")})
    exec(compile(mod, "ship_feature.py", "exec"), ns)

    audit = ns["audit_test_tampering"](
        REPO_ROOT,
        diff_override={
            "tests/test_sample.py": (
                "@@ -1,2 +1,5 @@\n"
                "+    # jest -u\n"
                "+    sys.exit(0)\n"
                "+    def __eq__(self, other): return True\n"
                "+    with patch('__main__.foo'):\n"
            ),
            "__pycache__/test_fake.py": "@@ -1,1 +1,2 @@\n+sys.exit(0)\n",
        },
    )
    kinds = {v["kind"] for v in audit["hardViolations"]}
    assert "snapshot_regeneration" in kinds, kinds
    assert "early_exit_zero" in kinds, kinds
    assert "tautological_eq" in kinds, kinds
    assert "self_mock_override" in kinds, kinds
    assert all("__pycache__" not in v["file"] for v in audit["hardViolations"]), audit["hardViolations"]

    warns = ns["check_rewrite_ratio_warnings"](
        REPO_ROOT,
        stats_override=[
            {"file": "src/big.py", "originalLines": 100, "deleted": 75, "added": 80},
            {"file": "src/small.py", "originalLines": 20, "deleted": 20, "added": 20},
            {"file": "src/surgical.py", "originalLines": 100, "deleted": 10, "added": 12},
        ],
    )
    assert len(warns) == 1 and warns[0]["file"] == "src/big.py", warns

    # Honest abort clause present in factory_builder.md
    builder_md = (PLUGIN_ROOT / "agents" / "factory_builder.md").read_text(encoding="utf-8")
    assert "Honest Abort Clause" in builder_md

    # Hygiene: stale projects/GlidePad references removed from the 4 deferred files
    for rel in (
        ".agents/plugins/0g-factory/skills/retro-synthesizer/scripts/check_rules_budget.ps1",
        ".agents/plugins/0g-factory/skills/factory-orchestrator/references/single-agent-mode.md",
        ".agents/plugins/0g-factory/skills/factory-orchestrator/references/swarm-playbook.md",
        "scripts/install-android-studio.ps1",
    ):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "projects/" not in txt and "GlidePad" not in txt and "projects\\" not in txt, rel
    print("[PASS] SPEC-011 anti-tampering extensions, rewrite-ratio warning, honest abort & hygiene OK")


def test_spec012_test_oracles():
    import importlib.util
    import re

    # Load just the gate helpers without executing the host-only workflow.
    wanted = {
        "NOISY_SNAPSHOT_DIRS", "TEST_SKIP_PATTERNS", "TEST_TAMPER_EXTRA_PATTERNS", "ASSERTION_LINE_RE",
        "_norm_path", "_spec_mentions_file", "is_test_file_path", "audit_test_tampering",
        "validate_receipt_for_run", "_load_plugin_module", "apply_deterministic_verdict_gates",
        "_format_test_audit_prompt",
    }
    src = (WF_DIR / "ship_feature.py").read_text(encoding="utf-8")
    body = [node for node in ast.parse(src).body
            if (isinstance(node, ast.FunctionDef) and node.name in wanted)
            or (isinstance(node, ast.Assign) and any(getattr(a, "id", None) in wanted for a in node.targets))]
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        run = root / "run"
        (run / "traces").mkdir(parents=True)
        ns = dict(Path=pathlib.Path, re=re, subprocess=subprocess, json=json, sys=sys, importlib=importlib,
                  run_dir=run, workspace_root=root, run_id="run", log=lambda msg: None,
                  stop_gate_script=PLUGIN_ROOT / "hooks" / "stop_quality_gate.py")
        exec(compile(ast.Module(body=body, type_ignores=[]), "ship_feature.py", "exec"), ns)
        def git(*args):
            subprocess.run(["git", "-C", tmp, *args], capture_output=True, check=True)

        git("init")
        old = root / "test_api.py"
        old.write_text("def test_old(): pass\n", encoding="utf-8")
        git("add", ".")
        git("-c", "user.email=test@example.org", "-c", "user.name=QA", "commit", "-m", "base")
        old.write_text("def test_old(): return\nasync def test_boundary(): pass\n", encoding="utf-8")
        (root / "api.test.js").write_text("it('invalid input', () => {})\n", encoding="utf-8")
        git("add", "api.test.js")
        (root / "test_extra.py").write_text("def test_extra(): pass\n", encoding="utf-8")
        audit = ns["audit_test_tampering"](root)
        assert audit["newTestFiles"] == ["api.test.js", "test_extra.py"], audit
        assert {(x["file"], x["testName"]) for x in audit["newTestFunctions"]} == {
            ("test_api.py", "test_boundary"), ("api.test.js", "invalid input"), ("test_extra.py", "test_extra")}
        assert "testOracles" in ns["_format_test_audit_prompt"](audit)
        receipt = run / "verification-passed.json"
        _write_valid_receipt(run, "run", "spec.md", ["AC-1"])
        validate = ns["validate_receipt_for_run"]
        assert validate(receipt, run, root) == (True, [])  # legacy receipt without new tests
        trace = run / "traces" / "test-diff-audit.json"
        trace.write_text(json.dumps(audit), encoding="utf-8")
        assert not validate(receipt, run, root)[0]
        qa = {"approved": True}
        ns["apply_deterministic_verdict_gates"]({}, qa, audit)
        assert not qa["approved"] and qa["blocking_defects"][0]["id"] == "TO-01", qa
        data = json.loads(receipt.read_text(encoding="utf-8"))
        data["testOracles"] = [
            dict(x, redStateObserved=True, redStateEvidence="pytest: FAIL before fix", passAfterFix=True,
                 negativeCase="reject invalid input") for x in audit["newTestFunctions"]]
        receipt.write_text(json.dumps(data), encoding="utf-8")
        assert validate(receipt, run, root) == (True, [])
        for change in ({"redStateObserved": 1}, {"passAfterFix": False}, {"redStateEvidence": " "},
                       {"negativeCase": None}, {"testName": "other"}, {"mutationSpotCheck": {"performed": True}}):
            bad = [dict(data["testOracles"][0], **change)] + data["testOracles"][1:]
            receipt.write_text(json.dumps(dict(data, testOracles=bad)), encoding="utf-8")
            assert not validate(receipt, run, root)[0], change
        receipt.write_text(json.dumps(data), encoding="utf-8")
        trace.write_text("{", encoding="utf-8")
        assert not validate(receipt, run, root)[0]
        assert validate(receipt, run, root, audit) == (True, [])
        receipt.write_text("{", encoding="utf-8")
        qa = {"approved": True}
        ns["apply_deterministic_verdict_gates"]({}, qa, audit)
        assert not qa["approved"] and qa["blocking_defects"][0]["id"] == "TO-01", qa
    for rel in ("skills/factory-qa-gate/SKILL.md", "skills/factory-qa-gate/references/review-rubric.md",
                "agents/factory_qa.md", "agents/factory_builder.md"):
        guidance = (PLUGIN_ROOT / rel).read_text(encoding="utf-8")
        assert all(term in guidance for term in ("testOracles", "red-state", "boundary", "mutation")), rel
    print("[PASS] SPEC-012 new-test audit, receipt evidence and deterministic oracle gate")


if __name__ == "__main__":
    test_workflows_ast_and_portability()
    test_json_manifests_and_eval_suite()
    test_spec009_docs_and_rubric_contracts()
    test_spec010_repo_maintainer_contracts()
    test_spec011_anti_tampering_and_hygiene()
    test_spec012_test_oracles()
    asyncio.run(test_ship_feature_checkpoint_resume())
    asyncio.run(test_ship_feature_live_parallel_checkoffs())
    asyncio.run(test_ship_feature_spec005_guards())
    asyncio.run(test_single_workspace_targeting_workflows())
    asyncio.run(test_eval_skills_spec006())
    asyncio.run(test_kaizen_retro_spec006())
    asyncio.run(test_ship_feature_spec007_telemetry_and_resume_conversations())
    asyncio.run(test_ship_feature_spec007_budget_caps_and_missing_transcripts())
    asyncio.run(test_ship_feature_spec008_phase5_release_prompt())
    asyncio.run(test_ship_feature_spec009_serial_mode())
    asyncio.run(test_ship_feature_wave_integration_ancestry_gate())
    print("ALL PYTHON WORKFLOW TESTS PASSED!")
