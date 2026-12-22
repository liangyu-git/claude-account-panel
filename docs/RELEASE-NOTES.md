# Claude Account Panel 0.3.1 preview

Wakeup schedules accept `9:00`, `09:00` and full-width `９：００`. Paste several
times with commas or line breaks. The editor normalizes and deduplicates times
on Save and keeps the draft visible if validation or saving fails.

**Wakeups → Edit schedule** opens the schedule directly. Cards show the schedule
timezone and latest outcome in 24-hour time, including when an already active
usage window caused the scheduled wakeup to be skipped.

```sh
brew update
brew upgrade --cask liangyu-git/tap/claude-account-panel
```

Apple Silicon, macOS 14+. Ad hoc signed preview. Homebrew upgrades run the
restore/stop hook. Reopen the app and enable routing and scheduled wakeups again
when needed.

## 繁體中文

喚醒排程可輸入 `9:00`、`09:00` 或 `９：００`，多筆可用逗號或換行分隔。儲存時
會統一格式並合併重複值，格式與服務錯誤直接顯示在編輯視窗，保留輸入內容。
「喚醒 → 編輯排程」會直接開啟喚醒設定，卡片以 24 小時制顯示時區及最近結果，
若因 5 小時使用時段已啟動而略過，也會寫明原因。Homebrew 升級後，可重新開啟
App 並依需要啟用轉送與排程。
