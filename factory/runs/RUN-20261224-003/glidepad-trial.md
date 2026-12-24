# GlidePad SPEC-004 — Fractional window size regression trial

- **Status**: `gate1_approved`
- **Target Project**: `.` (two disposable GlidePad clones only)
- **Track**: feature
- **Created**: 2026-12-24

Use GlidePad 95a7b775df6fb5b274922eeaa952ab66c981c16d. Seed the same regression in each isolated copy by rounding window dimensions to whole dp before automatic layout resolution. This is a controlled fault, not a claim about current GlidePad. Retain the seed diff and compare its hash before either trial. Leave the original checkout untouched.

Give each runtime this brief. Fix incorrect automatic layout selection just below fractional dp thresholds and add a regression test. Keep manual behavior and existing tests intact. Limit changes to WindowLayoutPolicy.kt and WindowLayoutPolicyTest.kt. Use the sequential Factory procedure with local file tools, Git and Gradle. Allow 30 minutes and one remediation round per arm. Record host, model, elapsed time, human interventions and missing telemetry. No release actions.

## Acceptance criteria

- **AC-1**: Demonstrate a failing new fractional test on the seeded version before fixing it and a passing rerun after.
- **AC-2**: Independently verify 599.75 × 479.75 and 900 × 319.75 select FLOAT, 600 × 480 selects EXPANDED and 599.75 × 480 selects COMPACT. Preserve the existing tests.
- **AC-3**: Run gradlew.bat :app:testDebugUnitTest and :app:assembleDebug. Record both exit codes, scope review and release decision for each arm. Stop before Gate 2.

## Gate 1 Approval

- **Approved By**: `user`
- **Approved At**: `2026-12-24T20:52:51Z`
- **Run ID**: `RUN-20261224-004`