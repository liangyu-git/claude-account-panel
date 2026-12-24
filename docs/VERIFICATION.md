# Verification / 驗證紀錄

Local verification was performed on Apple Silicon, macOS 26.0.1, using Xcode's
Swift compiler and Homebrew Python 3.13.18. The earlier domain tests also passed
on system Python 3.9.6; supported public source/runtime requirements remain those
in the README.

| Evidence | Scope |
| --- | --- |
| Python unittest suite | 166 tests: config/revisions, usage/backoff, rules, storage/rollback, DST/claims, delegated auth, runtime, lifecycle, real loopback transport, isolated service process, profile discovery, onboarding and terminal integration. |
| First run and terminal integration | Read-only suggestions never open credential files; import leaves source files in place; setup progress and completion persist. Real subprocesses verify original command/stdin/cwd/ANSI/model/context/cost preservation, blank output, optional creation, ownership conflicts, local switching, stale heartbeat, three-second timeout, corrupt-record retention, combined config/route/status-line rollback and uninstall restoration. |
| Seeded account simulation | 24,000 transitions across 20 accounts, including quota, auth/provider failure and switching states. |
| Ranked return | Fresh-reset 3→2→1 recovery, strict rank independent of legacy preference, cooldown/emergency, stale/disabled/invalid/provider-paused ranks, manual pins, conflicting settings, and 1,000 seeded order/eligibility scenarios across 20 accounts. Atomic complete-list saves, stale revisions, malformed/conflicting edits and append-after-removal are covered. |
| Native account ordering | Actual NSItemProvider own-process payload round trip, session nonce validation, missing/removed targets, bounded payload, stable-ID movement and 1,000 moves across 100 IDs. This does not establish a real mouse drag or VoiceOver walkthrough. |
| Concurrent settings | 120 serialized store writes and 150 racing manual selection updates with monotonic revisions. |
| Streaming/control | Concurrent pinned streams, available separate control capacity, 100 simultaneous streams with responsive controls, one shared identity check for a renewed login, definite 401/429 failover, no partial replay, malformed chunk/gzip/Host/Origin/auth rejection. |
| Process/lifecycle | Fake CLI timeout/group cleanup, paused repeated auth failure, manual/scheduled wakeup overlap, literal prompt arguments, restore-before-uninstall, failed-restore retention, and one-time restoration of switching/wakeups after an upgrade, including manual, expired, damaged and repeated cases. Homebrew itself is not exercised by these tests. Real service processes keep their ports after a normal stop and a kill, and leave an occupied port to its owner. Draining is exercised with streams held by a mock upstream, including an abandoned upgrade; a real `brew upgrade` with draining has not been run. Three 16-hour simulations with known true usage, rate-limited lookups, idle periods and service restarts check that no account with quota left is abandoned and no request is refused while an account has quota. |
| Packaged lifecycle smoke | Actual bundled Python helper started an empty LaunchAgent service, authenticated state read succeeded, uninstall removed the job, and only the test-created empty state was cleaned. Zero imported profiles/model requests; the working prototype was untouched. |
| Published Homebrew lifecycle | v0.1.0 downloaded anonymously with matching SHA256; the cask exactly matched the release asset. Actual `brew install --cask --appdir=<isolated test directory>` and `brew uninstall --cask` succeeded. Bundled Python helper reported 0.1.0; installed ARM64 app signature remained valid. Authenticated service state succeeded with `/usr/bin/false` as the Claude executable. Uninstall restored an owned synthetic route, retained synthetic conversation/settings and recovery records, disabled scheduling and removed public jobs/app/CLI link. Only test-created state was cleaned. |
| Published 0.2 Homebrew lifecycle | After explicitly removing this test cask’s trust, a fully qualified install automatically trusted only the named cask and installed 0.2.0 in an isolated app directory. Verified ARM64/signature/quarantine, installed Python helper/version, synthetic status-line delegation, authenticated service state and actual cask uninstall. Original statusLine/route/history were restored, scheduler/jobs/app/CLI removed, real user settings unchanged, and only synthetic test state cleaned. No model requests. |
| Swift placement | 427 assertions across horizontal, vertical, negative-origin and short displays. |
| Native popover surface | 40 repeated-resize/light/dark assertions verify that an opaque AppKit surface and its SwiftUI child cover the full content bounds. The synthetic native popover records window/content frames and renders its own background. Live prototype UI-only update measured matching 604-point heights while preserving the service PID and settings. |
| Native first-open regression | A real NSPopover fixture failed before the fix with a 500×604 window around a 360×480 surface. After the fix, 126 checks across two local displays cover cold opens, data loading, reused sizes, full-window containment and header origin. A separate production PanelView fixture adds 100 checks for guide/accounts/rules/preferences viewports. Assertion counts depend on connected displays. |
| Rule editing | Swift draft checks cover explicit apply, popover/view recreation, failed/conflicting saves, duplicate submission, later edits during an in-flight save and explicit discard. Production scene fixtures reset SwiftUI identity and retain a dirty store-owned draft across actual guide/accounts/rules/preferences windows. |
| Swift/Python contract | Empty, ready, manual and changed-identity states decode; null configuration fields survive encoding; old service responses cannot replace a restarted service's state. |
| UI evidence | Actual fictional SwiftUI light/dark 1x/2x, 500×603 and 360×500, account/rule/preferences/add/profile/wakeup forms; independent visual and static UX review. See [UI review](UI-REVIEW.md). |
| TLS sanity | An unauthenticated HEAD to the fixed Anthropic root completed certificate verification and returned HTTP 404. No model or account request was sent. |
| Package pipeline | Ad hoc codesign verification, bundled-resource checks, ZIP path validation, version/hash-pinned cask syntax, SHA256 verification and read-only DMG signature/content comparison via `scripts/verify-release.py`. |
| GitHub PR merge identity | Three checks allow only the official GitHub service no-reply address and user privacy addresses; other GitHub-domain and personal email addresses remain flagged. |
| Public data | Source, all Git blobs/commit metadata, built resources and decoded ZIP entries scanned with `scripts/audit-public.py --history`; findings must be resolved before delivery. |

Commands are in the README and release guide. Tests use fake identities, fake
credentials, a fake CLI and loopback upstreams. They do not consume real model
quota. No direct Keychain or real model call is part of the test suite.

The Homebrew lifecycle test preserved quarantine. macOS rejected the unapproved
ad hoc app and killed its shell CLI before execution; no first-launch approval
or GUI interaction was performed. The bundled helper was exercised through the
same explicit Homebrew Python used by the cask's uninstall hook. Local
`brew fetch` and cask style passed. `brew audit --cask --online` could not run
because Homebrew rejected this Mac's outdated Command Line Tools; no system
developer tools were modified.

UI screenshots and static reviews do not establish task completion through real
mouse/keyboard interaction. A clean-machine Homebrew install from a published
remote, official sign-in/real-model round trip, OS notification permissions and
interactive accessibility/multi-display walkthrough remain release-candidate
smoke tests. Source publication is separate from publishing release assets or the Homebrew cask.

The working private prototype remains separate. Its 1.0.5 top-background fix was
installed independently; the background service stayed running, and the native
window and content frames matched within the selected screen's usable bounds.

## 繁體中文

本機使用 Apple Silicon、macOS 26.0.1 與 Homebrew Python 3.13.18 驗證。
166 個 Python 測試涵蓋設定、規則、失效／限流、多帳號、串流、程序、排程及還原，
並加入首次設定、只讀 profile 偵測、原始狀態列委派、空白輸出、第三方變更保留、
逾時與設定／連線／狀態列一起還原；
另有 20 帳號共 24,000 次狀態轉換、427 個螢幕定位斷言與 Swift／Python 資料契約。

介面使用虛構資料實際渲染，經獨立視覺與靜態 UX 檢查；不把截圖當成真實操作通過。
測試沒有執行真實模型或讀取鑰匙圈。安裝包需通過簽章、資源、雜湊、cask、唯讀 DMG
與完整歷史／個資掃描。公開 v0.1.0 已通過匿名下載／SHA256、實際 Homebrew 隔離安裝與
移除；已驗證合成連線設定還原、對話保留、排程停用及背景工作移除，沒有真實模型請求。
測試保留 quarantine；尚未允許首次開啟的 App／shell CLI 被 macOS 擋住，生命週期透過
cask 同樣使用的 Homebrew Python 驗證。`brew fetch` 與 style 通過；本機 online audit
因 Command Line Tools 過舊而無法執行，沒有修改系統開發工具。
真正乾淨機器從公開 Homebrew 安裝、官方登入／真實對話、通知
授權及互動無障礙／多螢幕走查，仍屬發布前人工 smoke test。

原始碼、版本化預覽安裝包及 Homebrew cask 均會分別驗證與發布。私人原型維持獨立；已安裝的 1.0.5 頂端背景修正
沒有重啟其背景服務，原生面板與內容尺寸一致且位於螢幕可用範圍內。

0.2.0 另已完成公開安裝包的匿名下載、SHA256、簽章、唯讀 DMG 與 42 份資源對照發布 commit。
實際從未信任狀態執行完整名稱的 Homebrew 安裝，會自動信任單一 cask；移除時已驗證
合成狀態列／路由還原、歷史保留、排程停用，真實使用者設定未變更。GUI 首次允許與
完整滑鼠／鍵盤走查仍未執行，測試沒有移除 quarantine。

## 0.3.0 ranked-return evidence

The actual three-account rule view was rendered at 500×604 and 360×480, in
light/dark English/Traditional Chinese and at Retina scale. The three rows fit at
the normal size; at the smallest size the form scrolls above the fixed save bar.
No credentials or real profiles appear in these images. Running stream transport
is unchanged and covered by the existing pinned-stream tests. The private local
installation separately adopted the policy after a naturally idle window; its
rank-3 to rank-2 recovery was observed without a test model request. That local
observation is not a clean-machine public-package test.

0.3.0 新增 1,000 次順位／可用性模擬，並驗證原生拖曳資料往返、100 個 ID 共
1,000 次移動、完整清單驗證、衝突與過期版本不部分儲存。一般尺寸可見三列，
最小視窗捲動表單且固定保留儲存列。實際滑鼠拖曳與 VoiceOver 仍待互動驗證。
