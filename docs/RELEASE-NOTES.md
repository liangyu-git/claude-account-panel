# Claude Account Panel 0.2.0 preview

Start with a guided setup: offer an existing local Claude Code profile, explain
account switching and routing scope, configure independent wakeups, and choose
whether to integrate the terminal status line. Import keeps login and conversation
files in place. Optional features start off; setup can be skipped, resumed or
reopened, and ends with a summary of saved choices.

Status-line integration preserves your script and its input, environment, model,
context and cost display. It replaces this app's connection text with
`profile:<account name>` or appends that label. Without an existing status line,
the guide asks whether to create one. Blank output stays hidden; disabling and
uninstalling restore the original setting. Labels use local state, without usage
API polling or model calls. Later edits by another tool are preserved.

Existing profiles, routing consent and preferences are retained. New installs
opt into opening at login. New coverage includes profile discovery, setup
progress, original-status-line delegation, restoration, concurrent changes,
write failures, stale service state and bounded script execution.

```sh
brew tap liangyu-git/tap
# Homebrew 7+ only, once:
brew trust --cask liangyu-git/tap/claude-account-panel
brew install --cask claude-account-panel
# Already installed:
brew upgrade --cask claude-account-panel
```

Apple Silicon, macOS 14+, official Claude Code and Homebrew Python 3.13 required.
This is an ad hoc signed early preview, without Apple notarization. If macOS blocks
first launch, use Privacy & Security → Open Anyway. Real-model, clean-machine,
interactive accessibility and arbitrary third-party status-line compatibility
remain preview checks; see the verification and product journey documents.

## 繁體中文

新增首次設定教學：詢問是否沿用本機 Claude Code 登入，再說明切換規則、轉送
範圍、獨立喚醒與選用的狀態列整合。登入／對話保留原位，選用功能預設關閉；
可略過、接續或重看，最後列出實際儲存的設定。

狀態列會保留原腳本、輸入、環境、模型、上下文與費用顯示，只替換本工具的
連線文字為 `profile:<帳號名稱>`，或加入標籤；原本沒有狀態列時先詢問是否新增。
刻意隱藏的輸出保持隱藏，關閉／移除時還原原設定，其他工具後續修改會保留。
標籤只讀本機狀態，不呼叫用量 API 或模型。新安裝改為自行選擇登入時開啟，
既有使用者保留原偏好。

支援 Apple Silicon、macOS 14 以上；需官方 Claude Code，Python 由 Homebrew 安裝。
使用 ad hoc 簽章，尚未 Apple 公證。乾淨機器、真實模型、互動無障礙與任意第三方
狀態列的相容性仍屬預覽版驗證範圍。
