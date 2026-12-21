# Claude Account Panel 0.2.2 preview

Fixes the menu panel opening outside the display or leaving a large empty area
above its header. The actual native window and SwiftUI viewport now stay in sync
across cold opens, data loading, size changes and repeated opens. The first open
is placed before drawing; later opens retain native animation.

The first-run guide now has a five-step rail, a compact terminal/account visual,
directional step transitions and visible saving feedback. App and system reduced
motion preferences make changes immediate. Footer actions stay visible on small
displays, and repeated advance/save actions are guarded while saving.

Verification includes 114 offline core tests, 427 placement assertions, 40 opaque
surface assertions and actual native/production-view checks across local displays.
Rendered guide screens and finite motion sequences were inspected; an independent
visual/static UX review is recorded in the UI review notes. Live accessibility,
clean-machine sign-in and real-provider requests remain unverified.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview without Apple notarization.
Homebrew upgrades run the restore/stop hook; reopen the app and enable routing
and scheduled wakeups when wanted. Login profiles, conversations and rules remain.

## 繁體中文

修正首次開啟跑出螢幕、重新開啟後頂部出現大片空白。原生視窗與 SwiftUI 視口
會在首次顯示、資料載入、尺寸變更與反覆開關時維持同步，整個視窗保持在所選
螢幕內。首次先完成定位，後續保留原生開啟動畫。

首次教學加入五步進度、精簡的終端機／帳號圖像、方向一致的短轉場與儲存回饋。
支援系統與 App 的「減少動態效果」，小螢幕保留底部按鈕，儲存期間避免重複送出。

保留 114 個離線核心測試，擴充為 427 個定位、40 個背景斷言及實際原生視窗測試。
畫面與有限動畫序列已檢查；獨立視覺／靜態 UX 評審見 UI review 文件。尚未完成
真實輔助使用、乾淨機器登入與模型請求驗證。此預覽版尚未 Apple 公證。
Homebrew 升級後需重新啟用想使用的轉送與喚醒；登入、對話與規則保留。
