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
