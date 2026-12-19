# Fresh-Eye Visual QA & UI Craft Checklist

Use this checklist when verifying rendered web pages, mobile screens (Android Compose / Flutter), or generated visual documents (`visual_qa=true`).

## 1. Fresh-Eye Principle (Mandatory Isolation)

Never let the builder who generated UI or document code be the sole visual verifier — confirmation bias hides rendering defects. Capture rendered screenshots or previews, then inspect every screen/viewport in a **fresh read-only subagent context** (`factory_qa` or `factory_reviewer`) that did not author the markup.

### Platform Rendering Delegation
- **Web UI**: Capture desktop + mobile screenshots via the `browser` subagent or `chrome-devtools` / `a11y-debugging` skills (pair with `modern-web-guidance` during build).
- **Android / Jetpack Compose**: Render `@Preview` images via `compose-preview` (`android preview render`) or capture emulator screenshots via `android-device-hub`.
- **Flutter**: Run widget/golden checks and invoke `flutter_a11y_agent` for WCAG compliance.
- **Documents / Slides**: Convert rendered pages/slides to PNGs (`soffice` / `pdftoppm` / `gdocs readonly export --format png`) and inspect **every page**.

## 2. Visual Defect Thresholds (Blocking vs. Advisory)

### Blocking (`critical` / `high`)
1. **Text Overflow & Clipping**: Truncated labels, buttons clipping text, horizontal scrollbars caused by overflowing containers, or unreadably wrapped headers.
2. **Element Collisions & Overlap**: Overlapping buttons, cards, floating toolbars, modals, or footers colliding with main content (including under soft keyboard / IME or safe-area insets).
3. **Broken Responsive / Viewport Layout**: Controls unreachable or pushed off-screen at target mobile, tablet, or desktop breakpoints.
4. **Severe Contrast or A11y Failure**: Illegible text-on-background contrast, missing focus indicators on primary actions, or tap targets too cramped for touch input.

### Advisory (`medium` / `low`)
- Cramped whitespace / inconsistent margins or alignment drift between sibling elements.
- Visual hierarchy muddiness (competing primary CTAs, weak focal point).

## 3. UI Craft & Anti-Pattern Guardrails (During Spec / Build)

When a spec calls for a custom or user-facing UI (without overriding explicit brand/design-system specs):
- **Commit to intentional direction first**: Define one clear aesthetic/functional focal move before writing markup — both refined minimalism and bold maximalism work when intentional.
- **Avoid generic "AI slop" defaults**: Do not default blindly to generic fonts (`Inter`, `Arial`, `Space Grotesk`), purple-on-white boilerplate gradients, or cookie-cutter card grids when the product domain warrants a distinct typography, palette, or spatial rhythm.
- **User/Brand Override**: Explicit user brand tokens, existing app themes (e.g., Material 3 dynamic color), or design specs always override these defaults.
