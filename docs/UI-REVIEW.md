# Native UI review / 原生介面檢查

The selected direction remains a non-detachable native menu-bar popover with a
clearly orange selected account. All public screenshots use fictional identities.
Actual SwiftUI windows were rendered at 1x/2x in light/dark appearance, primarily
500×603pt, plus 360×500pt and actual account/profile/wakeup forms. Owned-window
capture uses ScreenCaptureKit's current-process API; no desktop or real account
screenshots were captured.

An isolated visual reviewer assessed the existing interface polish without a
numeric score, following oil-ui's existing-interface review protocol. A separate
isolated reviewer performed **static UX review only**. Neither read implementation
code or interacted with real accounts. Review task identifiers were
`/root/visual_review` and `/root/static_ux_review`.

The main findings and changes were:

- Metadata was too faint/small: increased quota/reset/query text to 12pt and
  strengthened contrast, including a darker semantic warning color in light mode.
- Persistent header/context occupied too much space: removed the redundant brand
  subtitle, reduced header padding and compacted route context in settings tabs.
- Narrow navigation relied on icons: switched to short visible names with fuller
  help labels, retaining native segmented controls.
- Adding another account was difficult to discover: made Add a named header action.
- Monitoring versus shared routing needed a next step: unshared profiles now state
  that their sessions keep their existing route and offer a setup link; the route summary
  opens setup when no source profile has opted in.

The orange full-card surface/badge, native controls and fixed save controls were
retained. Motion is limited to native popover/sheet presentation and an
interruptible 120ms selected-card transition; app and system reduced-motion
settings suppress the custom transition. Functional tests cover the underlying
state, validation, persistence and transport; they are separate from visual review.

Interactive UI behavior, screen-reader traversal, notification permission,
real provider login, and normal-speed multi-display interaction were not certified
by these static reviews. The private prototype's original popover fix was compiled,
installed without restarting its service, and passed native frame diagnostics.

## 繁體中文

維持原生不可拆離彈出面板與整張橘色使用中帳號。實際渲染虛構帳號的深淺色、
1x／2x、窄版與設定表單後，由隔離的視覺及靜態 UX 評審各檢查一輪。
評審沒有讀程式或操作真實帳號，沒有把靜態檢查當成互動測試通過。

依問題提高時效／重設資料的字級與對比、縮減常駐區、窄版改具名分頁、
讓新增入口有文字，並在尚未接管的目錄提供共用轉送的下一步。
保留原生表單、固定儲存列及橘色帳號卡。真實登入、通知授權、讀屏與多螢幕手感
仍需互動驗證；狀態與儲存／串流功能另以測試驗證。

## 0.2 first-run guide

Rendered the actual SwiftUI guide inside the panel at 500×603 points in light
Traditional Chinese and dark English, plus 360×500 points, and inspected 1x/2x
reading-size evidence. Native control-active appearance is fixed for deterministic
synthetic captures. The computer-use surface did not authorize this custom app;
there was no mouse/keyboard UI walkthrough.

Independent isolated reviews `/root/onboarding_visual_review` (visual extension
review, no score) and `/root/onboarding_static_ux` (static UX) used the rendered
screens only, without source or implementation rationale. Both identified an
unmarked status-line preview with no opt-ins, an unlabeled prefilled account name,
and routing scope separated from its switch and absent from the final summary.
The visual review also noted unequal card widths.

Corrections: labeled the editable account name; explicitly marked format previews
and unchanged status lines; aligned option card widths; grouped routing scope
with its switch; listed actual routing/status-line choices in the summary and
added a return-to-routing action. Also kept separate quota windows when reopening
the guide, added resume/restart entries, and improved light-mode control contrast.
Fixed footer actions, five-step progress, native controls and optional unchecked
terminal choices were retained. The main agent re-rendered and checked the fixed
views. Native action feedback, 160ms step transitions and a single 180ms entrance
respect reduced motion; normal-speed feel and accessibility traversal remain
unverified. Drafts/revisions, saved progress, input delegation and restoration
are exercised separately by backend/process tests.

首次教學已做實際原生渲染與獨立視覺／靜態 UX 評審，依意見修正狀態列預覽的
語意、名稱欄位、轉送範圍、完成摘要與選項寬度。保留固定操作列；沒有把截圖
或後端測試當成真實滑鼠／鍵盤、讀屏或動效手感已通過。

## Native popover top surface

A live prototype report exposed a gap missed by content-only renders: its native
window measured 664 points high while the hosted background covered 604 points.
The shared fix uses an opaque AppKit root container, with the SwiftUI hosting
controller as a resizable child. Native AppKit still clips the arrow and corners;
the background no longer depends on SwiftUI's content-size updates.

The updated live UI measured 604/604 points for window and content, opaque and
inside the selected display. Its service PID and Claude settings stayed intact.
The public app uses the same container. Forty frame/opacity assertions cover
light/dark and repeated 510×664 → 510×604 → 360×480 → 640×720 resizing. A synthetic
native NSPopover fixture records frame diagnostics and caches only its own view;
it does not access a user's desktop or account data. The earlier content-only
screenshots remain accurate for the unchanged inner UI. No new visual direction
or independent review was needed for this local background correction.


## 0.2.2 first-open and guided motion

The original surface-only test missed a reused native window retaining its old
size. A failing real NSPopover regression and the production PanelView fixture
now cover the actual window, content viewport, display containment and header
origin. Explicit viewport dimensions prevent a long first-run guide from imposing
a larger window minimum. Native synthetic evidence measured matching 500×604
window/surface dimensions after the fix.

The guide uses a five-node rail, a finite terminal/account entrance, short page
feedback and immediate pending-save indication. Its content changes in one stable
viewport rather than keeping overlapping old and new text. Reduced motion skips
movement. The footer stays fixed, and short viewports omit the illustration to
prioritize identity and controls.

Independent reviewers `/root/first_open_visual_review` (existing-interface visual
review, no score) and `/root/first_open_static_ux` (static UX) inspected actual
500×604, 360×480, light/dark and 1x/2x renders. They found no demonstrated hard
blocker, but flagged routing scope below the fold, hidden narrow-screen import
identity, and an unclear selected-account summary. The follow-up moves scope
before advanced controls, names the routing save action, reduces short-screen
decoration, and explicitly names the selected account. The main agent rechecked
the resulting screens and finite entrance/step-transition frames.

App and Rex UI control were unavailable, so these are static/owned-window checks,
not a live usability or normal-speed motion assessment. No Rex authorization
animation was directly inspected. Real mouse/keyboard and accessibility coverage
remain unverified.


## 0.2.3 rounded clip and visible rule saves

A user report showed that removing inherited native safe areas also removed too
much breathing room. The explicit viewport now keeps a 10-point inset on all
edges while preserving the synchronized window/background. Native checks require
the header to remain near the top AND clear the rounded clip horizontally and
vertically (126 checks across two local displays). Production fixtures reset view
identity so every named tab renders and verify draft retention (100 checks).

Rules now have a fixed Save & apply footer with textual dirty/pending/failure/
applied states and the actual saved global thresholds. A store-owned editing
session retains inputs across view recreation and failures and preserves edits
made during an older save. The main agent inspected actual dark/light, 500×604
and 360×480 renders of dirty, saving and failed states, plus a native popover.
This was a scoped component refinement with self-review, not a new independent
UX walkthrough. No provider/model request or live accessibility walkthrough was
performed. The existing native menu presentation and orange active card remain.

## 0.3.0 numbered drag order

Actual synthetic Rules views show Personal, Studio and Research numbered 1–3,
with drag handles and move menus. The section is shown only when ranked return is
enabled, avoiding a false rank promise under the legacy preferred-account policy.
The saved rule footer stays fixed while the form scrolls. At 500×604 all three
rows fit; 360×480 requires scrolling. English/light, Traditional Chinese/dark and
Retina renders were inspected for truncation and rounded-edge clearance. Public
images use fictional identities only. Reduced motion suppresses reorder animation.
Native provider/movement checks pass; live mouse/keyboard dragging and VoiceOver
have not been validated.

已檢查虛構三帳號的 1–3 順位、把手、替代移動選單及固定儲存列；一般尺寸三列可見，
小視窗內容捲動。僅啟用順位時顯示排序器，避免與舊優先帳號策略混淆。
已檢查中英文、深淺色與 Retina 畫面，未宣稱真實拖曳或 VoiceOver 已通過。
