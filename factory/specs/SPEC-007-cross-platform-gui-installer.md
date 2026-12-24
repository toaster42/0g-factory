# SPEC-007: Cross-Platform GUI Installer

- **Status**: `draft`
- **Target Project**: `.`
- **Owner / Requester**: Repository owner
- **Created**: `2026-12-11`

## 1. Problem Statement

Installing the Software Factory Antigravity plugin currently requires cloning the repository and running a platform-specific shell or PowerShell script. Provide a familiar, guided installer that obtains a known factory version, installs the plugin, and clearly explains prerequisites and errors.

## 2. Target Users & Context

Developers using Antigravity on Windows, macOS, or desktop Linux. The repository uses Python and PowerShell, with shell scripts on POSIX; CI runs Python suites on all three OS families and the Windows PowerShell suite on Windows. The installer should not require users to install Python to launch its GUI. The plugin's own runtime requirements are separate and must be detected or clearly communicated.

## 3. Scope

### In Scope

- A Python-based, standard-looking desktop GUI packaged as a standalone Windows executable, macOS app bundle, and Linux executable.
- Select a destination for the factory source, with a sensible user-writable default and a folder picker.
- Fetch a build-time-pinned repository commit: use Git when available; otherwise download an archive for the same commit. Explain that archive installs are not Git checkouts.
- Install a copy of the bundled Antigravity plugin using the existing platform-appropriate installer, after checking runtime and installer prerequisites.
- Show progress, actionable failures, and a success summary identifying the source and plugin locations.
- Detect existing source destinations and plugin installs; preserve them unless the user explicitly chooses an update, and provide a safe update path.
- Build configurations, automated tests, CI build/smoke checks, and user/developer documentation.

### Non-Goals

- Android Studio installation, mobile platforms, native MSI/PKG/DEB/RPM packages, automatic self-updates, or publishing releases without separate approval.
- Requiring Git or a separately installed Python interpreter merely to launch the GUI. This does not waive external Python requirements of the installed plugin's hooks.
- Code signing or notarization credentials; document unsigned-build warnings and the steps needed for distribution.
- Reworking unrelated plugin hooks or the existing uninstall flow.

## 4. Functional Requirements & User Stories

1. As a new Antigravity user, I can run a GUI, choose where the factory files go, and install the plugin without manually invoking a script.
2. As a user without Git, I can install the same pinned source version from an archive and understand its limitations.
3. As an existing user, I can decline an update without changing my current files, or explicitly update with a recoverable backup.
4. As a maintainer, I can build and verify packages for each supported OS and trace each package to its source revision.

## 5. Acceptance Criteria

- **AC-1**: Standalone GUI artifacts are built for Windows, macOS, and Linux; the packaged application starts on its target platform without a separately installed Python interpreter. It offers a directory picker, an editable user-writable default destination, an install action, progress, and a final result.
- **AC-2**: Each build embeds and displays a full immutable source commit ID. With Git present, the installer obtains and verifies that commit; without Git, it obtains the archive for that same commit and tells the user that the resulting folder is not a Git checkout. Neither path silently substitutes a branch tip or different revision.
- **AC-3**: On a fresh install, the GUI invokes the existing Windows PowerShell or POSIX plugin installer in copy mode, checks its exit status, and reports success only after the source folder and global Antigravity plugin copy exist. Paths with spaces are supported.
- **AC-4**: Before making changes, the GUI detects missing prerequisites, including the shell or PowerShell required by the platform installer and the external Python runtime required by plugin hooks, and provides actionable guidance. Git absence alone does not block the archive path. The GUI reports unsupported platforms and unwritable destinations without proceeding.
- **AC-5**: Existing source destinations and plugin copies are detected before mutation. Declining or cancelling leaves both unchanged. An explicitly confirmed update stages the new source, backs up affected existing source and plugin data, replaces them only after staging succeeds, and attempts restoration on failure; backup locations and any restoration failure are reported. Existing unrelated files and plugin configuration are not deleted or overwritten.
- **AC-6**: Network, archive extraction, subprocess, and filesystem failures produce a clear error and never report success. Archive extraction rejects path traversal, absolute paths, and unsafe links; downloads use HTTPS and are bounded. Installer subprocesses receive argument lists rather than interpolated shell commands.
- **AC-7**: Automated tests cover Git and archive paths, revision verification, missing prerequisites, paths with spaces, conflicting installations, cancellation, update/rollback, unsafe archives, and subprocess failures using isolated temporary directories and mocked network/processes. Tests do not modify a developer's real Antigravity configuration.
- **AC-8**: CI builds the three platform artifacts and performs platform-appropriate launch or smoke checks, alongside existing test suites. Build metadata records the pinned commit; artifacts are available from CI without publishing a release.
- **AC-9**: Documentation explains supported platforms and architectures, downloads and launch instructions, plugin/runtime prerequisites, default and custom paths, Git versus archive behavior, update/backup and recovery, unsigned-application warnings, troubleshooting, and reproducible build/test commands.

## 6. Security, Privacy & Operational Requirements

- Use a fixed official repository origin and a full pinned commit. Do not execute downloaded source until its expected identity has been checked; use a build-time integrity value for the archive as well as commit verification for Git.
- Never embed credentials or send user paths or telemetry to third parties. Display what will be downloaded and where files will be written.
- Stage downloads outside existing destinations and clean only installer-owned temporary files. Do not follow destination symlinks for destructive replacement; handle partial updates explicitly.
- Treat existing installer scripts as potentially destructive to the plugin copy: perform the backup and confirmation steps before calling them.
- No automated release, push, or package publication before Gate 2 approval.

## 7. Decisions

- [x] Distribute standalone GUI applications, rather than requiring users to launch a Python script.
- [x] Support Antigravity first; Android Studio is out of scope.
- [x] Fall back to a source archive when Git is absent.
- [x] Pin the downloaded source to the installer build's revision.
- [x] Ask before replacing existing installations, and provide an explicit update path.
- [x] Install a plugin copy rather than a link.

## 8. Gate 1 Approval

- **Approved By**: Pending
- **Approved At**: Pending
- **Run ID**: Pending

# Technical Spec: SPEC-007 — Cross-Platform GUI Installer

- **Linked PRD**: `factory/specs/SPEC-007-cross-platform-gui-installer.md`
- **Target Project**: `.`
- **Stack Profile**: Python GUI and packaging alongside existing PowerShell and POSIX shell installers; CI on Windows, macOS, and Linux. Stack detection also found PowerShell and existing Python CI suites.

## 1. Architecture Overview

Separate a GUI controller from a testable install engine. A platform adapter locates prerequisites and invokes the existing script; a source provider fetches and validates the pinned revision into a staging directory. A transaction layer handles collision detection, backups, promotion, and best-effort recovery. Packaging embeds the revision and archive integrity metadata; CI builds on each target OS.

## 2. Interfaces & Contracts

- GUI collects the destination and explicit consent; it never silently updates an existing install. Default source location is a user-writable `0g-factory` folder under the user's home directory.
- Fresh install and confirmed update share the staged install engine. The Antigravity destination defaults to the existing scripts' user config location; installation uses copy mode.
- The build must define the exact source commit and corresponding archive digest before packaging. The GUI shows the version and any external runtime requirements.
- Errors are presented in the GUI with diagnostic details and recovery guidance; no shell string interpolation is used for paths.

## 3. File Ownership Partitioning

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | T-01 | Install engine and transaction handling | `installer/core/**` | — |
| 1 | T-02 | GUI | `installer/gui/**` | — |
| 2 | T-03 | Packaging and CI | `installer/packaging/**`, `.github/workflows/**` | T-01, T-02 |
| 2 | T-04 | Tests and documentation | `tests/**`, `README.md`, `installer/README.md` | T-01, T-02 |

The architect may refine ownership before implementation to account for shared interfaces.

## 4. Verification & Test Strategy

- Unit and integration tests exercise AC-2 through AC-7 with temporary destinations and controlled network/subprocess doubles, including failure and rollback cases.
- Build and launch/smoke-check each artifact on its corresponding CI platform for AC-1 and AC-8. Record exactly which architectures and runner environments were exercised.
- Validate documentation against the real package outputs and prerequisites for AC-9. Run the existing Python and Windows verification suites as applicable.
- Manual GUI review on all three platforms supplements automated tests for usability, visible progress, warnings, and accessibility; limitations are recorded in the release packet.

## 5. Risks & Rollback Plan

- GUI bundling, platform architectures, desktop availability in CI, and unsigned binaries may affect distribution. Document tested combinations and remaining manual checks rather than claiming untested support.
- The installed plugin uses external interpreters even though the GUI is bundled; prerequisite checks and documentation must distinguish these requirements.
- Replacements can fail midway; retain backups, report recovery paths, and never claim successful rollback unless verified. Reverting the feature removes its installer and build configuration without touching existing user installations.
