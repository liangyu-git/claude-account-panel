# Claude Account Panel 0.3.7 preview

- An account that has reset stays selected while idle. Previously the panel could switch
  away and back for hours whenever its last usage reading was a few minutes old.
- When the active account runs out, a spare account with a reading up to 30 minutes old can
  take over. Previously requests could be refused although other accounts had quota.
- The usage lookup interval is now a choice from 2 to 30 minutes. Faster saved values become
  2 minutes. Lookups also slow down after a rate limit instead of hitting it repeatedly.
- A service restart keeps the selected account while its login is confirmed.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. Upgrades from 0.3.6 wait up to 10 minutes
for replies to finish; from 0.3.5 or earlier, let your sessions go idle first. Upgrades from
0.3.4 or later restore switching and wakeups when the panel reopens within 24 hours; from
0.3.3 or earlier, enable both once by hand.

## 繁體中文

- 帳號重置後，閒置時會維持選用。先前只要用量讀數過期幾分鐘，就可能來回切換數小時。
- 目前帳號用完時，可切到 30 分鐘內查過用量的備用帳號。先前即使其他帳號有額度，請求仍可能被拒絕。
- 用量查詢間隔改為 2 到 30 分鐘的選項，原本更快的設定會改成 2 分鐘。被限流後也會自動放慢，
  不再反覆觸發限流。
- 服務重啟後，會先保留原本選用的帳號，等待登入確認。

從 0.3.6 升級時，最多會等 10 分鐘讓回覆跑完；從 0.3.5 或更早版本升級，請先讓 session 閒置。
從 0.3.4 或之後的版本升級時，24 小時內重新開啟面板會自動恢復共用切換與喚醒排程；從 0.3.3
或更早版本升級，仍需手動開啟一次。
