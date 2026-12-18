# Claude Account Panel 0.2.1 preview

Fixes an exposed strip of system background above the menu panel. The popover now
keeps one opaque background across its full window when SwiftUI content resizes.
Native anchoring, corners, arrow, outside-click dismissal and account highlighting
remain in place. Light/dark and repeated-resize coverage adds 40 frame/opacity
assertions to the existing 114 core tests and 156 placement assertions.

Includes the [0.2.0 guided setup and status-line integration](https://github.com/liangyu-git/claude-account-panel/releases/tag/v0.2.0).

```sh
brew install --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. This is an ad hoc signed preview without Apple
notarization; use Privacy & Security → Open Anyway if macOS blocks first launch.
Homebrew upgrades run the restore/stop hook; reopen the panel and enable routing
and scheduled wakeups when wanted. Login profiles, history and rules are retained.

## 繁體中文

修正面板頂端露出不同底色的色帶。改用涵蓋整個原生彈窗的不透明背景，內容縮放
後仍完整覆蓋；保留原生定位、圓角、箭頭、點外收起與使用中帳號標示。新增深淺色
與反覆縮放的 40 個背景／尺寸斷言，另有 114 個核心測試與 156 個定位斷言。

包含 0.2.0 的首次教學與狀態列整合。需 Apple Silicon、macOS 14 以上；預覽版尚未
Apple 公證。Homebrew 升級會執行還原／停止服務，之後請重新開啟面板，依需要啟用
轉送與定時喚醒；登入、對話與規則均保留。
