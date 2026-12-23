# Claude Account Panel 0.3.4 preview

Homebrew upgrades now restore shared switching and scheduled wakeups. Open the panel
within 24 hours of the upgrade and the switches that were on return, once. Homebrew
normally reopens a panel that was running.

**Upgrading from 0.3.3 or earlier:** the older version turns both off without saving
their state, so enable them once by hand. Later upgrades restore them.

Homebrew uses the same step for upgrades and removals, so reinstalling and opening the
app within 24 hours of `brew uninstall` restores them too. Running
`claude-account uninstall` yourself leaves both off.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. An upgrade waits up to 15 seconds for
replies in progress, then closes them; upgrade while your sessions are idle.

## 繁體中文

透過 Homebrew 升級後，會自動恢復共用切換與喚醒排程：24 小時內開啟面板，就會恢復原本
開啟的項目，且只恢復一次。原本開著的面板通常會由 Homebrew 重新開啟。

**從 0.3.3 或更早版本升級：** 舊版會直接關閉兩者而不記錄狀態，請手動開啟一次；之後
升級就會自動恢復。

Homebrew 的升級與移除使用同一個步驟，因此 `brew uninstall` 後 24 小時內重新安裝並開啟
也會恢復。自行執行 `claude-account uninstall` 則會維持停用。

升級時最多等待進行中的回覆 15 秒，之後會關閉連線，請在 session 閒置時升級。
