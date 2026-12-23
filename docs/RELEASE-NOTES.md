# Claude Account Panel 0.3.3 preview

Many agents can now run in parallel. Earlier versions relayed only 8 requests at
once and answered the rest with a retryable 503. The relay now handles 256
simultaneous requests, accepts larger connection bursts and raises the service's
descriptor limit to match.

Agents that share a renewed login now wait for one identity check. Previously some
of them could receive an authentication error when several arrived together.

Provider rate limits still apply to the selected account.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. Homebrew upgrades run the
restore/stop hook. Reopen the app and enable routing and scheduled wakeups again
when needed.

## 繁體中文

現在可平行執行大量 agent。先前版本同時只能轉送 8 個請求，其餘會收到可重試的 503；
現在可同時處理 256 個，並能承受大量同時連線，服務的檔案數上限也會一併調高。

登入更新後，共用同一登入的 agent 會等候同一次身分確認；先前多個 agent 同時送出請求
時，部分可能收到登入錯誤。所選帳號仍受服務端本身的速率限制。

Homebrew 升級後，可重新開啟 App 並依需要啟用轉送與排程。
