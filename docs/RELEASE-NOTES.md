# Claude Account Panel 0.2.3 preview

Keeps text and controls clear of native rounded corners with a small explicit
content inset, while retaining the first-open/window sizing fix from 0.2.2.

Rule edits now have an always-visible **Save & apply** footer, unsaved/pending/
failure/applied feedback, saved global thresholds and Command-S. Closing the panel
or changing tabs preserves the draft for this app session; quitting does not save
it. Failed saves and edits made during an older request remain intact. Discard
explicitly reloads saved settings. Usage-query throttling is explained separately
from model quota; local thresholds do not change provider limits.

117 offline core tests, rule-draft tests, 427 placement assertions and native
surface/viewport checks pass. Actual light/dark and narrow rule states were
inspected. No real model request or live accessibility walkthrough was performed.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview, without Apple notarization.
Homebrew upgrades run the restore/stop hook; reopen and enable routing/scheduled
wakeups when wanted. Profiles, conversations, rules and recovery records remain.

## 繁體中文

補回圓角內側的安全間距，避免裁字，保留 0.2.2 的首次定位與視窗同步修正。
規則頁固定顯示「儲存並套用」、尚未儲存／儲存中／失敗／已生效，以及實際儲存的
全域門檻；支援 ⌘S。關閉面板或切換分頁保留本次 App 執行期間的草稿，結束 App
不會自動儲存。失敗與較慢儲存期間的新修改皆會保留；「還原修改」讀回已儲存設定。
用量查詢限流與模型額度分開說明，本機門檻不會改動服務端限制。
117 個離線核心測試、規則草稿、427 個定位及原生視窗測試通過，已檢查深淺色與
小視窗畫面。未執行真實模型請求或互動輔助使用走查。Homebrew 升級後依需要重新
啟用轉送與喚醒，登入、對話、規則與復原資料保留。預覽版尚未 Apple 公證。
