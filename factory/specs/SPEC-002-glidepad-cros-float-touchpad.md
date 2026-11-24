# SPEC-002: GlidePad — ChromeOS Touchpad Rework, Float Window Mode & Receiver Removal

- **Status**: `shipped`
- **Target Project**: `projects/GlidePad` (standalone nested Git repo → `toaster42/GlidePad`, branch `main`)
- **Owner / Requester**: User
- **Created**: `2026-11-23`

---

# Part I — Product Requirements Document (PRD)

## 1. Problem Statement
GlidePad's ChromeOS support is currently split between two roles: (1) a controller with a NavigationRail desktop layout, and (2) an embedded "Host Receiver" (`InAppReceiverManager` + `ReceiverDashboardScreen`) that turns the Chromebook into a UDP receiving host. The receiver role dilutes the product focus and adds maintenance surface. The controller role also wastes screen space: the touchpad is capped at 1000dp wide, and the manifest minimum window size (420×480dp) prevents GlidePad from being used in small floating windows such as ChromeOS's Float window state (Search+Z). Users want GlidePad on ChromeOS to be a great **touchpad**: in particular, it should keep working as a small always-handy floating window whose touchpad surface dynamically fills whatever size the window is.

## 2. Target Users & Context
- Chromebook / ChromeOS (ARC++ / ARCVM) users who control another PC, TV or presentation rig with GlidePad, often alongside other apps.
- Android tablets / Android desktop-windowing users with freeform resizable windows (same size-driven behavior).
- Phone users must see no regression: portrait and landscape phone layouts keep today's behavior, minus the Receiver tab.
- Stack: Kotlin 2.2 + Jetpack Compose (Material 3, BOM 2024.09.00), AGP 9.1.1, Gradle 9.3.1 wrapper, `compileSdk` 36, `minSdk` 24, JDK 17, Robolectric 4.16.1 + `compose ui-test-junit4` for JVM UI tests. The companion Python receivers are unchanged.

## 3. Scope
### In Scope
- **Remove ChromeOS Host Receiver mode** completely: `service/InAppReceiverManager.kt`, `ui/screens/ReceiverDashboardScreen.kt`, `AppScreen.RECEIVER`, the RECEIVER nav item, `MainViewModel.inAppReceiverManager`, `toggleInAppReceiver()`, `resetReceiverStats()`, receiver cleanup in `onCleared()`, the two receiver tests in `LocalhostLoopbackIntegrationTest.kt` (`testInAppReceiverManagerLifecycleAndTelemetry`, `testInAppReceiverRespondsToPingWithPong`), and all Host Receiver documentation in `README.md`, `docs/CHROMEOS_GUIDE.md` and `docs/ARCHITECTURE.md`.
- **Float window mode**: a touchpad-only layout in which the touchpad surface fills the entire window and resizes live with it. It is entered automatically when the window becomes small, or manually via a toggle button / `F` key, and exited via an overlay button / `Esc`.
- **Touchpad sizing rework**: remove the 1000dp width cap in normal mode, so the touchpad fills all available space in every layout.
- **Manifest window bounds**: lower the `<layout>` minimum to 240dp × 180dp (keep the 900×650dp default).
- **Keyboard shortcuts**: `1`–`5` = Touchpad, Keyboard, Quick Macros, Live Preview, Settings; `F` = toggle Float; `Esc` = exit Float, otherwise the existing dialog/back behavior.
- Extract a reusable, testable touchpad gesture surface shared by normal and Float layouts (gesture behavior must stay identical).

### Non-Goals (Explicitly Out of Scope)
- Programmatically entering ChromeOS's Float/PiP/always-on-top state (no public Android API exists; the user floats the window with Search+Z or the window caption menu, and GlidePad reacts to its size).
- Android Picture-in-Picture mode.
- ChromeOS/ARC device detection or ChromeOS-only code paths.
- Changes to the wire protocol, `NetworkStreamManager`, `BluetoothHidManager`, `TouchpadEngine` kinematics, the Python receivers, Firebase or the Keyboard/Macros/Preview/Settings screens beyond navigation wiring.
- Persisting the manual Float override across process restarts.

## 4. Functional Requirements & User Stories
1. As a Chromebook user, when I float GlidePad (Search+Z) or resize it to a small window, I want it to switch automatically to a full-window touchpad so I can control my PC from a tiny corner window.
2. As a user in any window size, I want a Float toggle button on the touchpad screen and an `F` shortcut so I can enter Float mode manually, and an exit button / `Esc` to leave it.
3. As a user, I want the touchpad to resize live with the window in every mode, with no wasted margins and no 1000dp cap.
4. As a user in Float mode, I want a small status dot showing the connection state (green = connected/streaming, amber = pairing, rose = disconnected) without a full header.
5. As a maintainer, I want the unused ChromeOS Host Receiver mode removed so the codebase focuses on the controller/touchpad role.

## 5. Acceptance Criteria (Testable)
Every AC maps to an automated JVM test (`.\gradlew.bat :app:testDebugUnitTest`) or a deterministic check:

- **AC-1 (Layout policy thresholds)**: The pure function `WindowLayoutPolicy.resolve(widthDp: Float, heightDp: Float): LayoutMode` returns `FLOAT` when `(heightDp < 480 && widthDp < 600) || min(widthDp, heightDp) < 320`; otherwise `EXPANDED` when `widthDp >= 600`; otherwise `COMPACT`. A table-driven test covers at least: 600×480→EXPANDED, 599×479→FLOAT, 411×891→COMPACT, 891×411→EXPANDED, 300×700→FLOAT, 1280×800→EXPANDED, 240×180→FLOAT, 360×640→COMPACT.
- **AC-2 (Auto + manual override semantics)**: `FloatModeController` (pure Kotlin, exposes `StateFlow<Boolean> isFloat`) behaves as follows. With no override, `isFloat` = auto (`resolve(...) == FLOAT`). `toggle()` sets override = `!isFloat`. `exitFloat()` sets override = `false`. A window-size update that **changes** the auto value clears any override. A size update that leaves the auto value unchanged keeps the override. Unit tests cover each transition.
- **AC-3 (Float layout contents)**: When rendered in Float mode, the stateless root frame `MainLayoutFrame` shows nodes tagged `float_touchpad_surface`, `float_status_dot` and `float_exit_button`, and shows **no** nodes tagged `desktop_navigation_rail`, `bottom_nav_bar`, `connection_header`, `touchpad_quick_controls` or `physical_buttons_bar` (Robolectric Compose test).
- **AC-4 (Live resize in Float)**: In a Robolectric Compose test, a Float host of 400×300dp gives the `float_touchpad_surface` bounds equal to 400×300dp (±1dp). After the host size state changes to 320×240dp, the bounds equal 320×240dp (±1dp).
- **AC-5 (Width cap removed)**: The normal-mode touchpad surface (`main_touchpad_surface`) inside a 1600×900dp host is wider than 1000dp, and no `widthIn(max = 1000.dp)` remains in `TouchpadScreen.kt` or `TouchpadSurface.kt` (test + grep).
- **AC-6 (Toggle & exit controls)**: Clicking `float_toggle_button` (in the normal touchpad quick-controls bar) invokes the toggle callback. Clicking `float_exit_button` invokes the exit callback. Controller-level tests confirm the resulting `isFloat` values.
- **AC-7 (Keyboard shortcuts)**: The pure function `resolveShortcut(key, isFloat, isDialogOpen, currentScreen): ShortcutAction` maps: `1`..`5` → select TOUCHPAD, KEYBOARD, MACROS, VIRTUAL_SCREEN, SETTINGS; `F` → ToggleFloat; `Esc` → CloseDialog if a dialog is open, else ExitFloat if `isFloat`, else GoToTouchpad if not on TOUCHPAD, else None; `6` → None. Unit-tested.
- **AC-8 (Manifest bounds)**: A JVM test parsing `app/src/main/AndroidManifest.xml` asserts `MainActivity` `<layout>` has `minWidth="240dp"`, `minHeight="180dp"`, `defaultWidth="900dp"`, `defaultHeight="650dp"`, and `resizeableActivity="true"`.
- **AC-9 (Receiver removed)**: `AppScreen.entries` is exactly `[TOUCHPAD, KEYBOARD, MACROS, VIRTUAL_SCREEN, SETTINGS]` (unit test). `InAppReceiverManager.kt` and `ReceiverDashboardScreen.kt` no longer exist. A search of `projects/GlidePad/app/src`, `README.md`, `docs/CHROMEOS_GUIDE.md` and `docs/ARCHITECTURE.md` for `InAppReceiverManager|ReceiverDashboard|toggleInAppReceiver|resetReceiverStats|AppScreen.RECEIVER|Host Receiver` returns zero matches (`docs/WIRE_PROTOCOL.md` is excluded because "Host Receiver" there refers to PC receivers).
- **AC-10 (Gesture parity)**: A Robolectric Compose test with a standalone `TouchpadEngine` (lambda callbacks) shows that a one-finger drag on `float_touchpad_surface` produces at least one `onSendMouse` call with nonzero dx or dy, and a one-finger tap produces a click via the engine callbacks. The same surface composable backs both modes.
- **AC-11 (Regression suite)**: `.\gradlew.bat :app:testDebugUnitTest` passes with zero failures, `.\gradlew.bat :app:assembleDebug` succeeds, and the existing Python checks pass (`python -m py_compile` on all root `*.py`, `python test_receiver_integration.py`).
- **AC-12 (Docs)**: `docs/CHROMEOS_GUIDE.md` documents Float mode: Search+Z / caption menu, the automatic threshold, the toggle button, `F`/`Esc`, the 240×180dp minimum, and shortcuts 1–5. `README.md`'s ChromeOS section and architecture diagrams no longer mention Host Receiver mode or the in-app receiver.

## 6. Security, Privacy & Operational Requirements
- Removing `InAppReceiverManager` **closes an inbound UDP listener on port 8089** on ChromeOS/tablets, which reduces attack surface. No new permissions or network listeners may be added.
- Touch-to-packet latency must not regress: the Float surface reuses the exact same `pointerInput` gesture pipeline and `TouchpadEngine` calls, and adds no extra recomposition on the pointer hot path (the overlay must not read pointer state).
- Accessibility: the overlay exit button and the Float toggle have content descriptions and touch targets of at least 48dp. The status dot has a content description reflecting the connection status label.
- Never commit `app/google-services.json` (it is not in GlidePad's `.gitignore`; a local CI-style dummy may be created for builds but must stay unstaged).
- Local verification environment (verified on this workstation): Temurin JDK `17.0.21.1+2` (`C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2`), Android SDK at `C:\Users\micha\AppData\Local\Android\Sdk` (`platforms/android-36.1`, `build-tools/36.1.0` + `36.0.0`, `platform-tools`), gitignored `projects/GlidePad/local.properties` & `projects/GlidePad/debug.keystore`, and workspace-local sandboxed offline caches (`tmp/gradle-home` with `init.d/sandbox-robolectric.gradle`, `tmp/robolectric-deps`, `tmp/android-user-home`, `tmp/test-home`). `app/google-services.json` is not required because `googleServices.missing.passthrough=true` builds cleanly.

## 7. Open Questions & Decisions
- [x] Float activation (Resolved: automatic size-driven + manual toggle/`F`; override cleared when the auto decision changes).
- [x] Float contents (Resolved: full-window touchpad + status dot + exit button; no nav, header, quick bar, physical buttons or hint text).
- [x] Sizing (Resolved: fill all space in both modes; remove 1000dp cap; manifest min 240×180dp).
- [x] Platform scope (Resolved: purely window-size driven on any device; no ARC detection).
- [x] Receiver removal scope (Resolved: full removal of code, tests, nav, shortcuts and docs; Python receivers untouched).
- [x] **Local toolchain** (Resolved: installed Temurin JDK `17.0.21.1+2` at `C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2`, Android CLI + SDK at `C:\Users\micha\AppData\Local\Android\Sdk` with `platforms/android-36.1`, `build-tools/36.1.0` + `36.0.0`, `platform-tools`, gitignored `projects/GlidePad/local.properties` & `projects/GlidePad/debug.keystore`, and workspace-local sandboxed offline caches under `tmp/gradle-home` [with `init.d/sandbox-robolectric.gradle`], `tmp/robolectric-deps` [SDK 34 `android-all-instrumented`], `tmp/android-user-home`, and `tmp/test-home`; `app/google-services.json` is not required since `googleServices.missing.passthrough=true` builds cleanly).

## 8. Gate 1 Approval
- **Approved By**: `user`
- **Approved At**: `2026-11-24T05:45:30Z`
- **Run ID**: `RUN-20261124-002`

---

# Part II — Technical Specification

- **Linked PRD**: Part I above
- **Target Project**: `projects/GlidePad` (nested Git repo; builders use `workspace: "inherit"`, no branch/commit during waves)
- **Stack Profile (overrides `detect_stack.ps1`, which misreports `java`/`build.gradle`)**: Kotlin + Jetpack Compose Android app (Gradle Kotlin DSL `build.gradle.kts`, wrapper 9.3.1) + Python companion scripts. Run from `projects/GlidePad`:
  - build: `$env:JAVA_HOME = 'C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2'; $env:GRADLE_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\gradle-home'; $env:ANDROID_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\android-user-home'; .\gradlew.bat :app:assembleDebug --offline --no-daemon --console=plain`
  - test: `$env:JAVA_HOME = 'C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2'; $env:GRADLE_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\gradle-home'; $env:ANDROID_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\android-user-home'; .\gradlew.bat :app:testDebugUnitTest --offline --no-daemon --console=plain`
  - lint: `$env:JAVA_HOME = 'C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2'; $env:GRADLE_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\gradle-home'; $env:ANDROID_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\android-user-home'; .\gradlew.bat :app:lintDebug --offline --no-daemon --console=plain` (advisory, non-blocking unless new errors are introduced)
  - python: `python -B -c "import glob, py_compile; [py_compile.compile(f, doraise=True) for f in sorted(glob.glob('*.py'))]; print('PY_COMPILE_OK')"` and `python -B test_receiver_integration.py` (use `-B` so `__pycache__/` does not dirty `projects/GlidePad`)

## 1. Architecture Overview
```mermaid
flowchart TD
    BWC["BoxWithConstraints (MainActivity)"] -->|maxWidth/maxHeight dp| FMC["FloatModeController.onWindowSize()"]
    FMC -->|isFloat StateFlow| MLF["MainLayoutFrame (stateless)"]
    WLP["WindowLayoutPolicy.resolve()"] --> FMC
    WLP --> MLF
    MLF -->|FLOAT| FL["TouchpadSurface (fill window) + FloatModeOverlay"]
    MLF -->|EXPANDED| EX["NavigationRail + ConnectionHeader + screen content"]
    MLF -->|COMPACT| CP["Scaffold + bottom NavigationBar + screen content"]
    EX --> TS["TouchpadScreen (quick bar + TouchpadSurface + buttons)"]
    CP --> TS
    KS["resolveShortcut()"] --> MLF
```

## 2. Interfaces, Data Models & Contracts
Package `com.example.ui.layout` (new; files under `app/src/main/java/com/example/ui/layout/`):
- `enum class LayoutMode { COMPACT, EXPANDED, FLOAT }`
- `object WindowLayoutPolicy { const val FLOAT_MAX_WIDTH_DP = 600f; const val FLOAT_MAX_HEIGHT_DP = 480f; const val FLOAT_MIN_SIDE_DP = 320f; const val EXPANDED_MIN_WIDTH_DP = 600f; fun resolve(widthDp: Float, heightDp: Float): LayoutMode }` (rule in AC-1).
- `class FloatModeController { val isFloat: StateFlow<Boolean>; fun onWindowSize(widthDp: Float, heightDp: Float); fun toggle(); fun exitFloat() }` (semantics in AC-2; initial auto = false until the first size update).
- `sealed interface ShortcutAction { data class Select(val screen: AppScreen); data object ToggleFloat; data object ExitFloat; data object CloseDialog; data object GoToTouchpad; data object None }` and `fun resolveShortcut(key: androidx.compose.ui.input.key.Key, isFloat: Boolean, isDialogOpen: Boolean, currentScreen: AppScreen): ShortcutAction` (mapping in AC-7).
- `@Composable fun MainLayoutFrame(layoutMode: LayoutMode, currentScreen: AppScreen, onSelectScreen: (AppScreen) -> Unit, header: @Composable () -> Unit, floatContent: @Composable () -> Unit, screenContent: @Composable (AppScreen) -> Unit, modifier: Modifier = Modifier)`. This is the stateless shell holding the rail/bar/Scaffold logic moved out of `MainActivity`. Keep the existing tags `desktop_navigation_rail`, `rail_tab_*`, `desktop_content_stage`, `bottom_nav_bar` and `nav_tab_*`. In `FLOAT` it renders only `floatContent()` filling the frame.

Package `com.example.ui.components` (new files):
- `@Composable fun TouchpadSurface(engine: TouchpadEngine, modifier: Modifier = Modifier, showGestureHints: Boolean = true, surfaceTestTag: String = "main_touchpad_surface")`. Moves the existing multitouch `pointerInput` loop, finger-ring `Canvas`, crosshair and gesture-toast overlay out of `TouchpadScreen` **verbatim** (same thresholds: tap < 350ms & < 25px; swipe ≥ 3 fingers & > 80px). Fills the incoming constraints (no width cap).
- `@Composable fun FloatModeOverlay(status: ConnectionStatus, onExitFloat: () -> Unit, modifier: Modifier = Modifier)`. Top-start status dot (tag `float_status_dot`, color mapping identical to `ConnectionHeader`: `CONNECTED`/`STREAMING` → `AccentEmerald`, `PAIRING` → `AccentAmber`, `DISCONNECTED` → `AccentRose`, `contentDescription = status.label`). Top-end exit button (tag `float_exit_button`, ≥ 48dp touch target, `contentDescription` `"Exit float mode"`).

Changes to existing files:
- `TouchpadScreen.kt`: the quick-controls Row gets tag `touchpad_quick_controls` and a new Float toggle chip (tag `float_toggle_button`, `onToggleFloat: () -> Unit` parameter). The physical buttons Row gets tag `physical_buttons_bar`. The main area uses `TouchpadSurface(engine = viewModel.touchpadEngine, ...)`. All `widthIn(max = 1000.dp)` are removed.
- `ConnectionHeader.kt`: add `testTag("connection_header")` to its root (no other changes).
- `MainViewModel.kt`: remove the receiver members/functions/`onCleared` receiver stop and `AppScreen.RECEIVER`. Add `val floatModeController = FloatModeController()` plus delegating `onWindowSize`, `toggleFloatMode()` and `exitFloatMode()`.
- `MainActivity.kt`: `BoxWithConstraints` calls `viewModel.onWindowSize(maxWidth.value, maxHeight.value)` in a `LaunchedEffect(maxWidth, maxHeight)`. It collects `isFloat`, computes `layoutMode = if (isFloat) FLOAT else WindowLayoutPolicy.resolve(...)` (non-float branch: `EXPANDED`/`COMPACT`), routes key events through `resolveShortcut`, and renders `MainLayoutFrame` with `floatContent = { Box { TouchpadSurface(engine, Modifier.fillMaxSize(), showGestureHints = false, surfaceTestTag = "float_touchpad_surface"); FloatModeOverlay(stats.connectionStatus, viewModel::exitFloatMode) } }`. Five nav items. Current screen is preserved while floating.
- `AndroidManifest.xml`: `<layout android:minWidth="240dp" android:minHeight="180dp" .../>` (defaults unchanged).

## 3. File Ownership Partitioning (Disjoint Parallel Waves)
All paths are relative to `projects/GlidePad/`; Kotlin main = `app/src/main/java/com/example/`, tests = `app/src/test/java/com/example/`.

| Wave | Task ID | Title | Owned Paths | Depends On |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `T-01` | Layout contracts: policy, controller, shortcuts | `app/src/main/java/com/example/ui/layout/WindowLayoutPolicy.kt`, `app/src/main/java/com/example/ui/layout/FloatModeController.kt`, `app/src/main/java/com/example/ui/layout/KeyboardShortcuts.kt`, `app/src/test/java/com/example/layout/**` | — |
| 2 | `T-02` | TouchpadSurface extraction, Float overlay, toggle chip, cap removal | `app/src/main/java/com/example/ui/components/TouchpadSurface.kt`, `app/src/main/java/com/example/ui/components/FloatModeOverlay.kt`, `app/src/main/java/com/example/ui/screens/TouchpadScreen.kt`, `app/src/test/java/com/example/ui/TouchpadSurfaceUiTest.kt` | `T-01` |
| 2 | `T-03` | Manifest window bounds + manifest test | `app/src/main/AndroidManifest.xml`, `app/src/test/java/com/example/ManifestWindowConfigTest.kt` | `T-01` |
| 2 | `T-04` | Documentation rewrite | `README.md`, `docs/CHROMEOS_GUIDE.md`, `docs/ARCHITECTURE.md` | `T-01` |
| 3 | `T-05` | Root integration + receiver removal | `app/src/main/java/com/example/MainActivity.kt`, `app/src/main/java/com/example/MainViewModel.kt`, `app/src/main/java/com/example/ui/layout/MainLayoutFrame.kt`, `app/src/main/java/com/example/ui/components/ConnectionHeader.kt`, `app/src/main/java/com/example/service/InAppReceiverManager.kt` (delete), `app/src/main/java/com/example/ui/screens/ReceiverDashboardScreen.kt` (delete), `app/src/test/java/com/example/LocalhostLoopbackIntegrationTest.kt`, `app/src/test/java/com/example/ui/MainLayoutFrameUiTest.kt`, `app/src/test/java/com/example/AppScreenTest.kt` | `T-02`, `T-03` |

Receiver deletion lives in Wave 3 together with `MainActivity`/`MainViewModel`, so the app compiles after every wave. `T-02` keeps the `TouchpadScreen(viewModel, settings)` call signature source-compatible (new `onToggleFloat` parameter defaults to `{}`) so Wave 2 compiles before `T-05` wires it.

## 4. Verification & Test Strategy
- Unit / Robolectric (`@RunWith(RobolectricTestRunner::class)`, `@Config(sdk = [34])`, `createComposeRule()`): **every Robolectric test MUST include `@Config(sdk = [34])`** so offline sandbox runs resolve the cached SDK 34 instrumented framework JAR in `tmp/robolectric-deps` (automatically injected via `tmp/gradle-home/init.d/sandbox-robolectric.gradle`).
  - Test command (run in `projects/GlidePad`): `$env:JAVA_HOME = 'C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2'; $env:GRADLE_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\gradle-home'; $env:ANDROID_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\android-user-home'; .\gradlew.bat :app:testDebugUnitTest --offline --no-daemon --console=plain`
- Build (run in `projects/GlidePad`): `$env:JAVA_HOME = 'C:\Users\micha\AppData\Local\Programs\EclipseAdoptium\jdk-17.0.21.1+2'; $env:GRADLE_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\gradle-home'; $env:ANDROID_USER_HOME = 'c:\Users\micha\Documents\Projects\Software Factory\tmp\android-user-home'; .\gradlew.bat :app:assembleDebug --offline --no-daemon --console=plain`
- Python regression (run in `projects/GlidePad`): `python -B -c "import glob, py_compile; [py_compile.compile(f, doraise=True) for f in sorted(glob.glob('*.py'))]; print('PY_COMPILE_OK')"` and `python -B test_receiver_integration.py`
- Deterministic grep for AC-5 and AC-9.
- AC traceability: AC-1/2/7 → `layout/*Test.kt`; AC-3/4/6 → `ui/MainLayoutFrameUiTest.kt` + `ui/TouchpadSurfaceUiTest.kt`; AC-5/10 → `ui/TouchpadSurfaceUiTest.kt` + grep; AC-8 → `ManifestWindowConfigTest.kt`; AC-9 → `AppScreenTest.kt` + grep; AC-11 → full suite; AC-12 → reviewer doc check.

## 5. Risks & Rollback Plan
- **Toolchain & offline Robolectric**: JDK 17, Android SDK 36.1, and workspace-local Gradle/Robolectric caches (`tmp/gradle-home`, `tmp/robolectric-deps`) are verified (`TESTS=44, FAILURES=0`); Robolectric tests must stay pinned to `@Config(sdk = [34])` to avoid requiring network or external `~/.m2` access.
- **Auto-Float false positives** (e.g. phone split-screen < 480dp tall): mitigated by the manual exit, which holds until the auto decision changes.
- **Gesture regression from extraction**: mitigated by a verbatim move plus AC-10 parity tests.
- **Robolectric Compose sizing flakiness**: use explicit `Modifier.size(...)` hosts and ±1dp tolerance.
- **Rollback**: all work lands on the GlidePad feature branch `factory/RUN-20261124-002`. Revert by closing the PR, or `git -C projects/GlidePad revert <merge-commit>`. No data migrations.
