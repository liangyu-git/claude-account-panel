# Claude Account Panel 0.3.6 preview

`brew upgrade` lets replies finish before it stops the service, instead of closing them
after 15 seconds. New requests go directly to each session's own signed-in account
meanwhile, so accounts do not switch during the wait. The wait is limited to 10 minutes;
replies still running then are closed. A cancelled upgrade restores routing by itself.

The step belongs to the installed version, so it first applies when upgrading **from**
0.3.6 to a later version. For this upgrade, let your sessions go idle first: 0.3.5 and
earlier still close replies after 15 seconds.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. Upgrades from 0.3.4 or later restore
switching and wakeups when the panel reopens within 24 hours; from 0.3.3 or earlier,
enable both once by hand.

## 繁體中文

`brew upgrade` 會等回覆跑完才停止服務，不再於 15 秒後切斷。等待期間的新請求會直接走各
session 自己登入的帳號，不會自動換帳號。最多等 10 分鐘，到時仍未跑完的回覆會被關閉。
中途取消升級時，轉送會自動恢復。

停止步驟由已安裝的版本執行，因此要**從** 0.3.6 升級到之後的版本時才會生效。這次升級請先
讓 session 閒置：0.3.5 或更早版本仍會在 15 秒後切斷回覆。

從 0.3.4 或之後的版本升級時，24 小時內重新開啟面板會自動恢復共用切換與喚醒排程；從 0.3.3
或更早版本升級，仍需手動開啟一次。
