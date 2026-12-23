# Claude Account Panel 0.3.2 preview

Automatic return now recognizes early resets, such as a redeemed Claude reset
voucher. Usage could drop to zero while the provider kept the original reset
time, leaving a recovered account blocked until that time. A newer reading at or
below the threshold minus the re-entry margin now clears the block, for both the
5-hour and 7-day windows.

Return still requires a valid login, fresh usage for every applicable window, no
provider pause and the configured cooldown. Manual selection stays pinned.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. Homebrew upgrades run the
restore/stop hook. Reopen the app and enable routing and scheduled wakeups again
when needed.

## 繁體中文

自動切回現在能辨識提前重置，例如使用 Claude 重置優惠券。先前用量已歸零，但服務端
仍顯示原本的重設時間時，帳號會一直被擋到那個時間。現在只要較新的用量降到門檻減去
緩衝（含）以下就會解除封鎖，5 小時與 7 天時段都適用。

切回仍需登入有效、所有適用時段的用量都是新的、沒有服務端暫停，並經過切回冷卻；
手動指定維持不變。Homebrew 升級後，可重新開啟 App 並依需要啟用轉送與排程。
