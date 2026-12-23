# Unreleased

`brew upgrade` now lets replies finish before it stops the service, instead of closing
them after 15 seconds. New requests go directly to each session's own account meanwhile.
The wait is limited to 10 minutes. The step belongs to the installed version, so it first
applies when upgrading from this version to a later one.

`brew upgrade` 會等回覆跑完才停止服務，不再於 15 秒後切斷；等待期間的新請求會直接走各
session 自己的帳號，最多等 10 分鐘。停止步驟由已安裝的版本執行，因此要從這一版升級到
之後的版本時才會生效。

# Claude Account Panel 0.3.5 preview

The local service keeps the same port across restarts and upgrades. It previously chose
a new one each time, so a session retrying during an upgrade could fail with
`Connection refused (ECONNREFUSED)`. If another program has taken the port, the service
still picks a new one and leaves the other program alone.

Requests that arrive while logins synchronize after a restart now receive a retryable
response instead of an authentication error.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. An upgrade waits up to 15 seconds for
replies in progress, then closes them; upgrade while your sessions are idle. Upgrades
from 0.3.4 restore switching and wakeups when the panel reopens within 24 hours; from
0.3.3 or earlier, enable both once by hand.

## 繁體中文

本機服務重啟或升級後會沿用同一個連接埠。先前每次啟動都會更換，升級期間正在重試的
session 可能出現 `Connection refused (ECONNREFUSED)`。若該連接埠已被其他程式占用，
服務會改用新的，不影響對方。

重啟後登入同步期間送達的請求，現在會收到可重試的回應，不再顯示登入錯誤。

升級時最多等待進行中的回覆 15 秒，之後會關閉連線，請在 session 閒置時升級。從 0.3.4
升級時，24 小時內重新開啟面板會自動恢復共用切換與喚醒排程；從 0.3.3 或更早版本升級，
仍需手動開啟一次。
