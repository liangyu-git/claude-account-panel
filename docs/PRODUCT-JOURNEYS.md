# Product journeys / 使用者情境

The preview should help a new user reach a clear, reversible choice, rather than
require knowledge of local relay URLs, OAuth storage or LaunchAgents. Technical
mock coverage and native screenshot review are evidence of different things;
neither substitutes for a clean-machine provider and accessibility walkthrough.

| Situation | Product behavior | Evidence / limit |
| --- | --- | --- |
| No Claude Code installed | Explain the requirement, link official installation and offer retry. No login/profile is silently created. | Offline native view is implemented; real fresh-machine install remains manual. |
| An existing login is present | Suggest bounded local profiles and a saved identity; ask before registering the directory; verify through official Claude Code after import. | Synthetic discovery/import tests; no credential-file or Keychain read. Metadata is a suggestion, not proof of an active login. |
| No profile found | Add/import a directory, create a separate official login, or explore without importing. | Empty-state native view and discovery tests. Arbitrary shell aliases are not executed or parsed. |
| One account only | Allow monitoring; explain that fallback needs another enabled account. | Native copy plus zero/one/many-account core tests. |
| First shared routing | Explain destination account/organization, require profile consent, show scope beside the switch and in the saved summary. | Validation rejects routing with no consent; native/static review. |
| Another gateway controls a profile | Preserve its settings and report the conflict. Continue monitoring or explicitly resolve the other gateway first. | Ownership/conflict tests; no third-party gateway takeover. |
| Different quota windows | Keep separate 5-hour/7-day settings, including when reopening the guide. Advanced cooldown/fallback/reset behavior lives under Rules. | Config/rule tests and separate native fields. Quota is polled, not a guaranteed push feed. |
| Scheduled wakeups | Explain quota use; both the global switch and account schedule must be on. Sleeping Macs skip missed times. | Timezone/DST/restart/overlap tests with fake CLI; real provider/OS-sleep behavior remains manual. |
| Existing terminal customization | Ask before wrapping its exact command. Preserve stdin, cwd, environment, extra fields and script bytes. Replace only owned connection text or append a label. | Real subprocess tests with ANSI/model/context/cost text and restoration. Three-second command bound. |
| No status line | Ask whether to create a profile label; unchecked means no change. Preview says when no profiles are opted in. | Synthetic install/removal tests and reviewed native view. |
| Another tool changes statusLine | Preserve that edit; require review/re-enable rather than overwrite or nest wrappers. | Ownership/conflict tests. Recovery records stay private. |
| Monitoring or route override | Preserve original terminal output; a selected account does not prove every session uses it. | Route-hash/environment-override and stale-heartbeat tests. Project settings can override user settings. |
| Login expired or usage blocked | Offer sign-in/sync, distinguish query cooldown from model exhaustion, retain cached timestamps. | Auth/backoff/failover tests; provider endpoints can change. |
| Close halfway or save fails | Keep completed steps, stay on failure, retain the draft and offer reload after concurrent edits. Finish later exits; the menu can resume/restart. | Backend progress/revision tests and static UX review; live mouse/keyboard walkthrough pending. |
| Remove an account or uninstall | Restore owned routes/statusLine, stop owned jobs, preserve conversations/recovery records. Failed restoration blocks cleanup. | Lifecycle tests and published-package smoke; see verification report for version and scope. |

Before calling this stable: perform a clean-machine first-run/login, real model
round trip, keyboard/VoiceOver/multi-display walkthrough and upgrade exercise
with representative third-party status-line tools. Developer ID signing/Apple
notarization and Intel/non-macOS builds are not implemented.

## 繁體中文

目標是讓新使用者理解並完成可還原的設定。先問要不要沿用既有登入，再分別
選擇哪些目錄參與轉送、哪些帳號定時喚醒，以及是否變更狀態列。沒有帳號、
只有一個帳號、已有 gateway、用量查詢限流與登入失效，均有不同說明。
中途離開可接續；儲存失敗不跳到下一步；完成頁列出實際作用範圍。

既有狀態列與沒有狀態列會分開詢問。未勾選就不修改；選用後保留原腳本及
stdin／工作目錄／環境，只替換本工具的連線文字或新增 profile 標籤。監控模式、
不同有效連線或過期服務狀態不冒充正在轉送，其他工具後來的修改也會保留。

目前有合成資料測試與實際 SwiftUI 截圖、獨立視覺及靜態 UX 檢查。電腦操作工具
未授權此自訂 App，因此不宣稱滑鼠／鍵盤、VoiceOver 或真實帳號從頭走完已通過。
穩定版前仍需乾淨機器、真實模型、跨螢幕與第三方狀態列升級相容性實測；
Apple 公證、Intel 與其他作業系統尚未實作。


### First-open presentation

A cold-open popover must be inside the clicked display immediately, with its
header at the top. Reopening after a different size or loading accounts must not
change that. Real native and production-view fixtures cover this regression.
Small guide viewports omit the illustration so identity and consent stay earlier
in the scrollable content; the footer remains visible. The saved summary names
the selected account, and routing consent names both the affected profiles and
the account/organization destination. Reduced motion shows each step immediately.
