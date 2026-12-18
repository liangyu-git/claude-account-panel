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
