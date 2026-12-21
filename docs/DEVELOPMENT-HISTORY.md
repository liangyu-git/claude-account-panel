# Development history and provenance

This Git repository was initialized after the private prototype was developed.
The early commits are **retrospective, sanitized imports** of recovered source
files. Their Git timestamps record import time, not the original development time.
No original Git history existed to preserve or backdate.

## Before the recoverable snapshots

1. Separate Claude Code configuration directories isolated two subscription logins.
2. A menu-bar controller added usage polling, per-account wakeup, and inference routing.
3. An initial direct-Keychain implementation caused repeated macOS authorization
   dialogs, including reports of more than fifty prompts after Always Allow.
   The monitor and startup jobs were stopped; routing was restored and the stuck
   SecurityAgent UI was terminated. The implementation was removed entirely.
4. Authentication was delegated to the already-installed official Claude Code CLI
   using a private loopback handshake. The handshake terminates locally before
   inference; it does not fabricate successful model replies. Tokens stay in memory.

The complete first Keychain-reading source snapshot was not retained. It is
therefore documented here rather than invented as a historical commit.

## Recovered prototype 1.0.1

The UI, build script, and README were recovered from a saved development snapshot.
Common backend/CLI/test files were recovered from the surviving working tree;
where an exact version-specific backend was unavailable, this is a common
post-Keychain-removal snapshot, not a claim of byte-identical historical recovery.
Private profile aliases, machine paths, and job identifiers were replaced with
examples. No credentials, account IDs, email addresses, live configuration,
or workstation screenshots were imported.

## Subsequent private iterations

- 1.0.2: explicit multi-display positioning, adaptive height, and a draggable panel.
- 1.0.3: user feedback restored a non-detachable native menu popover; usage-query
  HTTP 429 messaging was distinguished from inference quota exhaustion.
- 1.0.4: the active account gained a full orange surface and high-contrast badge.
- 1.0.5: removed the nested rounded background on macOS 26. The content background
  now fills the native popover, including the chevron, and AppKit alone clips the
  outer shape. This avoids the translucent strip above the header.

Private 1.0.x iteration labels were never public releases. The portable public
preview starts at 0.1.0. Later commits record the actual hardening and packaging
work performed in this repository.

## Portable public preview development

The public implementation replaces the prototype entry points with a portable
Python package and separate SwiftUI models, store, views, editors and menu host.
The original implementation remains available in the retrospective commits;
obsolete prototype probes/tests were removed from the current tree rather than
presented as current public verification.

The implementation sequence was:

1. Specify whole-config validation, deterministic conflict/rule precedence,
   per-window usage freshness, reset proof, alias quota grouping and scheduling.
2. Test the domain using seeded multi-account transitions, invalid values,
   timezones/DST, concurrent claims, private storage and settings rollback.
3. Replace repeated credential access with bounded official-CLI delegation,
   private temporary files, one-time tickets, identity verification, memory-only
   tokens and a persistent pause after definite failure. Temporary identity
   lookup failures use delayed profile-only retries instead of relaunching CLI.
4. Integrate bounded control/relay workers, generation checks, exact identity
   review, streaming pinning, definite-rejection-only failover and restoration.
   Exercise concurrent streams, control responsiveness, malformed bodies,
   revoked logins, duplicate principals, rapid edits and uninstall failures.
5. Connect the native public UI to revisions and service generations. Preserve
   drafts on failed/offline saves, reject late responses from old processes,
   retain the native multi-display popover and orange selected account, and add
   bilingual account/rule/wakeup/preferences editors.
6. Inspect actual fictional-account SwiftUI light/dark and narrow renders.
   Independent visual and static UX reviews prompted larger/clearer metadata,
   less header space, named narrow navigation, a visible Add action and a direct
   setup link for profiles that have not joined shared routing.
7. Follow the existing codex-tally tap's ad hoc preview distribution pattern:
   explicit Homebrew Python, original icon, signed app, versioned ZIP/DMG,
   checksums, a pinned cask, owner-guarded draft-only release workflow and
   restore-before-uninstall. No remote or tap was changed during preparation.

Local runtime installation exposed an Expat ABI incompatibility between the
latest Homebrew Python bottle and this Mac's OS version. LaunchAgent property
lists now use macOS's native `plutil` codec instead of Python's optional XML path;
no system library or Homebrew bottle was patched. The core's JSON/TLS path and
native-codec lifecycle tests are verified separately.

The public app uses a distinct data root and job namespace. Development and
packaging never migrate the live private profiles or replace the working private
backend. Verification limits, including static-only UI review and pending
clean-machine/provider testing, are recorded in `VERIFICATION.md`.

The packaged helper also completed an empty-profile LaunchAgent start/state/uninstall smoke test on the development Mac, with zero model requests and no private prototype changes. A loaded-but-exited job is re-registered from the current bundle path so moving a manual install does not leave a stale launcher.

## Source publication

After local preparation and verification, the maintainer explicitly requested creation of a public `liangyu-git/claude-account-panel` repository and pushing the project. The README was reorganized around the original app icon, theme-aware fictional-account screenshots, concise feature comparisons and working source-install commands. Detailed instructions remain in bilingual usage guides. Downloadable release and Homebrew publication remain separate steps, so the README labels those commands as upcoming.

The first public CI run stopped before executing any steps because GitHub rejected
the retired `macos-14` runner configuration. CI and draft-release builds were moved
to a supported macOS 15 host while retaining the app's macOS 14 deployment target.
CI artifacts use a ZIP inside the artifact to preserve the app bundle and executable
permissions when downloaded.

A remote cold-start check subsequently timed out. The loopback listener was
changed to bind without HTTPServer's unnecessary reverse-hostname lookup, and a
regression check forbids DNS resolution during local listener construction. The
isolated-process readiness budget also accommodates slower hosted filesystems.

## Homebrew publication

The maintainer then requested direct Homebrew installation. The owner-scoped release workflow built v0.1.0; its downloaded draft assets were verified before publishing the public prerelease. The exact release cask was added to the existing `liangyu-git/homebrew-tap`, and the bilingual README and guides were changed to lead with Homebrew installation. Anonymous download/checksum and actual isolated Homebrew install/uninstall checks passed, including synthetic route restoration, conversation retention and scheduler/job cleanup. Quarantine was retained; interactive first-launch approval, clean-machine/provider and accessibility checks remain open. See [verification](VERIFICATION.md) for the scope and tool limitations.

## Guided setup and terminal labels

The next request shifted the focus to the first user's experience: offer the
existing login with consent, explain rules and independent wakeups, and optionally
replace an owned relay address with a readable profile label while preserving
terminal customization. A five-step native guide now persists progress and
supports skipping, resuming and review. Read-only profile suggestions do not
open credential files; registering a profile leaves its login/history in place.
New installs opt into opening at login, routing, scheduling and terminal changes
separately; existing preferences remain intact.

An ownership-checked private adapter delegates to the existing status-line command
without changing its script, stdin, cwd or environment. Local hashed-route display
snapshots follow selection without API polling. Tests cover blank output, ANSI,
concurrent edits, bounded execution, stale service state, failed writes, original
setting retention and uninstall. Independent visual/static UX reviews found
ambiguous previews, an unlabeled name field and separated routing scope; those
were corrected before packaging. Native screenshot evidence and backend tests
remain distinct from pending clean-machine/provider and interactive UI checks.

Published 0.2.0 assets were compared with the release commit before publication.
The Homebrew lifecycle smoke also exercised a previously untrusted cask and
confirmed that an explicit fully qualified install grants trust to that item.
The online install instructions were simplified to one command; manual trust is
needed only when another Homebrew operation asks for it. The versioned release
assets and tag remain tied to their verified source commit.

## Native popover background

A later live report showed that full-size content and SwiftUI safe-area background
alone did not cover every resize: the prototype window was 664 points tall while
its hosting view was 604. A shared opaque AppKit container now owns the background
and keeps its hosted SwiftUI view at the full bounds. The live UI-only update
measured 604/604 points and preserved the service PID and settings. Forty native
light/dark and resizing assertions now run with the UI contract. Inner screenshots
remain unchanged; actual native frame diagnostics cover the previously missed area.


## First-open viewport regression and guide refinement (0.2.2)

A later report showed that filling the background in 0.2.1 did not fully solve
native sizing. The reused NSPopover window could retain its previous frame while
its child had already resized. A real native fixture reproduced a 500×604 window
with 360×480 content; a long production guide also imposed a larger window minimum.

The fix gives the production view an explicit viewport, removes inherited native
safe-area padding from the SwiftUI host, synchronizes the actual reused window,
and clamps its whole frame to the selected display. The cold open is placed
before drawing. New regression fixtures exercise real popovers and the actual
PanelView tree, beyond background opacity or configured contentSize assertions.

The guide gained a five-step rail, finite terminal/account entrance, directional
step feedback, pending-save indicator and duplicate-save guards. System and app
reduced motion bypass animation. Independent visual/static UX reviews identified
hidden scope, narrow import identity and unclear selected-account summary. The
follow-up moves scope earlier, reduces decoration on short displays, adds the
selected account to the summary and labels the routing save action explicitly.
Animation evidence uses only the app's own synthetic window. It does not establish
live mouse/keyboard, VoiceOver, clean-machine login or real-provider verification.


The first PR CI run passed core and native presentation checks, then the public
scanner flagged GitHub's official no-reply committer on its synthetic merge.
The scanner now recognizes that exact public service identity; three regression
tests retain rejection of other GitHub-domain and personal addresses. No history
or private-data rule was removed to pass CI.


## Rounded content safety and explicit rule saves (0.2.3)

Follow-up feedback showed that a flush viewport needed explicit breathing room
inside native rounded corners. A shared viewport modifier now adds ten points on
every edge, with native header-origin and horizontal inset assertions.

An unsaved weekly-threshold edit was mistaken for an applied setting because the
prototype save button was below the fold. Its saved configuration still used the
previous threshold, and the local controller's threshold response appeared as a
terminal rate-limit error. The refined rule editor keeps Save & apply visible,
shows draft versus saved global thresholds, and retains a store-owned draft across
popover/tab recreation. Pending/failure feedback, Command-S, explicit discard and
in-flight-edit protection keep saving deliberate and recoverable. Provider limits
and routing policy are unchanged. Public fixtures also reset SwiftUI identity to
ensure each requested tab actually renders during native layout verification.

## Ranked recovery and drag ordering (0.3.0)

A single preferred account could not express returning from rank 3 to a recovered
rank 2 while rank 1 remained blocked. An opt-in ranked policy now evaluates every
higher eligible rank, retaining fresh reset proof, cooldown, alias accounting and
manual pins. Complete-list reorder actions save canonical priorities with the
policy in one validated revision; malformed or concurrent edits cannot partially
change settings. Legacy behavior remains the default.

The native editor adds numbered rows, own-process drag data with a per-drag nonce,
and move menus. Drops update only the session draft; explicit apply remains
required. Synthetic tests cover staged recovery, failures, conflicts and rapid
reorders. The native data provider and stable-ID moves are exercised separately
from visual renders; neither is reported as a real mouse or accessibility test.
The local controller was updated during a naturally idle window, preserving
profiles, thresholds and wakeup schedules. It subsequently selected the recovered
second rank; this private observation is distinct from public package validation.

單一優先帳號無法表示「1 還沒恢復時先從 3 回到 2」。0.3.0 因此新增選用的順位
切回、拖曳與替代移動選單，仍需明確儲存；完整清單與版本驗證避免部分套用。
預設相容舊策略，並保留登入、用量、服務端限制、手動指定與串流固定帳號的規則。
