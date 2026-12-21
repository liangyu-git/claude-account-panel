# Claude Account Panel 0.3.0 preview

**Drag accounts into rank 1, 2, 3… and return as each higher rank recovers.**

Enable **Rules → Return to the highest available rank**, drag the handles (or use
**… → Move up / Move down**), then **Save & apply**. From rank 3, recover to rank 2
first and then rank 1. Every return requires verified login, fresh quota/reset
confirmation, no provider pause and the return cooldown. Manual selection remains
pinned; replies already streaming retain their original account.

Existing installations keep the preferred-account policy until ranked return is
enabled. Disabled accounts are skipped; new accounts append. Order and rules save
in one validated revision; stale or conflicting edits retain the draft. The fixed
save footer, Command-S and rounded content inset remain in place.

130 offline Python tests pass, including 1,000 seeded ranked reorder/eligibility
scenarios in addition to the existing 24,000 transitions. Native drag-provider
round trips, 1,000 order moves across 100 IDs, rule drafts, placement and real
window checks pass. Fictional light/dark/narrow SwiftUI renders were inspected.
Real mouse dragging, VoiceOver and a clean-machine official-login round trip
remain unverified; no real model request was used by these tests.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview, without Apple notarization.
Homebrew upgrades run the restore/stop hook; reopen and enable routing/scheduled
wakeups when wanted. Profiles, conversations, rules and recovery records remain.

## 繁體中文

新增拖曳帳號順位，以及較前順位恢復後逐級切回。到「規則」開啟「較前順位可用時
自動切回」，拖曳排成 1、2、3…，再按「儲存並套用」。也可用每列「…」的往上移／
往下移。正在用 3 時，2 恢復先切回 2，1 恢復再回 1；必須有新用量與重設確認、
登入正常、沒有服務端暫停，並通過切回冷卻。手動指定保持鎖定，串流中的回覆維持
原帳號。既有安裝需自行啟用順位模式，停用帳號略過，新帳號排最後。

排序與規則整份驗證後儲存，衝突或過期版本保留草稿；固定儲存列、⌘S 與圓角安全
間距均保留。130 個離線 Python 測試通過，包含新增 1,000 次順位模擬；原生拖曳
資料往返、100 個 ID 共 1,000 次移動、草稿與視窗檢查通過，已檢查深淺色及小視窗。
尚未完成真實滑鼠拖曳、VoiceOver 與乾淨機器官方登入走查；測試未呼叫真實模型。
Homebrew 升級後依需要重新啟用轉送與喚醒，登入、對話、規則與復原資料保留。
預覽版尚未 Apple 公證。
