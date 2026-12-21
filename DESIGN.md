# Design direction

The active account and the reason it is active should be obvious at a glance.

Preserve the user-selected native menu-bar popover: anchored below the clicked
icon, non-detachable, adaptive to the selected display, dismissed outside or by
Escape. Do not turn it into a draggable utility window.

Use native SwiftUI controls and SF Symbols within the macOS UI. The app icon is
original artwork. System typography, readable 13–14 point body text, monospaced
quota digits, restrained surfaces, and one configurable accent form the base.
Semantic warning/error colors always have a text label as well.

The user's active-account preference is explicit: the entire active account row
uses a clearly visible orange surface, orange outline, and a high-contrast active
badge by default. Other accounts remain neutral. Appearance preferences may
choose accent-colored or neutral highlighting, but orange is the starting point.

An opaque AppKit container owns the full popover background, including its safe
area, and resizes the hosted SwiftUI view with it. Native clipping alone defines
the arrow and corners. SwiftUI content-size changes must never expose a strip of
the system material above the header.

The content viewport has explicit dimensions. Before and after native presentation,
synchronize the reused popover window with that viewport and fit its whole frame
to the selected display. SwiftUI must not inherit native window safe-area padding
above the header. An explicit 10-point inset keeps text and controls clear of
the rounded clip on every edge without recreating a large empty top area. The first open is placed before drawing; later opens retain
native animation. Long guide content scrolls instead of imposing a window minimum.

The first screen has one main subject: the active route. Its main action switches
between automatic rules and an explicit account. Account rows expose remaining
or used quota, reset time, freshness, and a clear account identity. Query cooldown,
quota exhaustion, disabled accounts, and expired login are distinct states.

Preferences support appearance, accent, density, menu-bar metrics, panel sizing,
language, and reduced motion. Per-account settings cover labels, priority,
threshold overrides, and independent wakeup schedules. Saving reports validation
or concurrent-edit conflicts without discarding the user's input.

Motion is short and interruptible: native popover opening, route/status feedback,
and quiet section changes. Reduced-motion mode makes state changes immediate.
No continuous decorative animation or unnecessary account portraits.

Public screenshots use deterministic fictional accounts only. Render the actual
SwiftUI views at normal and Retina scale in light and dark appearance; inspect
readability and key flows before publishing them. Visual evidence and functional
verification are recorded separately.

First use follows the existing native design: one opt-in decision at a time,
an import suggestion before any login/profile change, clear routing scope,
independent per-account and global wakeup switches, and optional terminal labels.
The guide can be skipped, resumed and reopened. Fixed footer actions remain
visible on small displays; content scrolls. Field labels stay visible when
prefilled, and previews explicitly distinguish unselected settings from results.
The final summary lists the actual routing scope and terminal choices. Use short
step transitions, native action feedback and a one-time entrance; reduced motion
makes these immediate. Light-mode mint controls use a darker shade for readable
text and button contrast. New installations opt into opening at login.


Rule editing uses a fixed, always-visible Save & apply footer. It reports unsaved,
pending, failed and applied states in text and shows the saved global thresholds.
The store owns the draft for the current app session, so popover dismissal and tab
changes preserve edits. Only explicit save/Command-S changes service settings;
explicit discard reloads them. Later edits survive slow or failed save responses.
