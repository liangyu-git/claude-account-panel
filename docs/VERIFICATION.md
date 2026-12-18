# Verification / 驗證紀錄

Local verification was performed on Apple Silicon, macOS 26.0.1, using Xcode's
Swift compiler and Homebrew Python 3.13.18. The earlier domain tests also passed
on system Python 3.9.6; supported public source/runtime requirements remain those
in the README.

| Evidence | Scope |
| --- | --- |
| Python unittest suite | 95 tests: config/revisions, usage/backoff, rules, storage/rollback, DST/claims, delegated auth, runtime, lifecycle, real loopback transport and isolated service process. |
| Seeded account simulation | 24,000 transitions across 20 accounts, including quota, auth/provider failure and switching states. |
| Concurrent settings | 120 serialized store writes and 150 racing manual selection updates with monotonic revisions. |
| Streaming/control | Concurrent pinned streams, available separate control capacity, definite 401/429 failover, no partial replay, malformed chunk/gzip/Host/Origin/auth rejection. |
| Process/lifecycle | Fake CLI timeout/group cleanup, paused repeated auth failure, manual/scheduled wakeup overlap, literal prompt arguments, restore-before-uninstall and failed-restore retention. |
| Packaged lifecycle smoke | Actual bundled Python helper started an empty LaunchAgent service, authenticated state read succeeded, uninstall removed the job, and only the test-created empty state was cleaned. Zero imported profiles/model requests; the working prototype was untouched. |
| Swift placement | 156 assertions across horizontal, vertical, negative-origin and short displays. |
| Swift/Python contract | Empty, ready, manual and changed-identity states decode; null configuration fields survive encoding; old service responses cannot replace a restarted service's state. |
| UI evidence | Actual fictional SwiftUI light/dark 1x/2x, 500×603 and 360×500, account/rule/preferences/add/profile/wakeup forms; independent visual and static UX review. See [UI review](UI-REVIEW.md). |
| TLS sanity | An unauthenticated HEAD to the fixed Anthropic root completed certificate verification and returned HTTP 404. No model or account request was sent. |
| Package pipeline | Ad hoc codesign verification, bundled-resource checks, ZIP path validation, version/hash-pinned cask syntax, SHA256 verification and read-only DMG signature/content comparison via `scripts/verify-release.py`. |
| Public data | Source, all Git blobs/commit metadata, built resources and decoded ZIP entries scanned with `scripts/audit-public.py --history`; findings must be resolved before delivery. |

Commands are in the README and release guide. Tests use fake identities, fake
credentials, a fake CLI and loopback upstreams. They do not consume real model
quota. No direct Keychain or real model call is part of the test suite.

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
95 個 Python 測試涵蓋設定、規則、失效／限流、多帳號、串流、程序、排程及還原；
另有 20 帳號共 24,000 次狀態轉換、156 個螢幕定位斷言與 Swift／Python 資料契約。

介面使用虛構資料實際渲染，經獨立視覺與靜態 UX 檢查；不把截圖當成真實操作通過。
測試沒有執行真實模型或讀取鑰匙圈。安裝包需通過簽章、資源、雜湊、cask、唯讀 DMG
與完整歷史／個資掃描。真正乾淨機器從公開 Homebrew 安裝、官方登入／真實對話、通知
授權及互動無障礙／多螢幕走查，仍屬發布前人工 smoke test。

原始碼公開、版本化 release 與 Homebrew cask 為分開步驟；後兩者尚未發布。私人原型維持獨立；已安裝的 1.0.5 頂端背景修正
沒有重啟其背景服務，原生面板與內容尺寸一致且位於螢幕可用範圍內。
