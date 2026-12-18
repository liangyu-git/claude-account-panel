# Claude Account Panel 0.1.0 preview

Native macOS menu-bar control for Claude Code subscription profiles, quota,
independent wakeups and shared account routing. Includes orange active-account
highlighting, English/Traditional Chinese, configurable rules and appearance,
bounded local transport and reversible per-profile routing.

Apple Silicon, macOS 14+, official Claude Code and Homebrew Python 3.13 required.
Ad hoc signed; not Apple notarized. Use macOS Privacy & Security > Open Anyway
when needed. The OAuth usage/profile endpoints may change.

Profiles, conversations and private recovery records are preserved on uninstall.
Read the README's organization/routing consent explanation before enabling
shared routing. This is an early prerelease. Local and hosted CI verification is documented;
real-model, interactive accessibility and clean-machine checks remain preview
limitations. Install with `brew install --cask liangyu-git/tap/claude-account-panel`.
Homebrew 7+ first needs `brew trust --cask liangyu-git/tap/claude-account-panel`.

原生 Claude Code 帳號／額度／喚醒與共用切換預覽版，支援橘色使用中底色、
英文／繁中與外觀／規則設定。需 Apple Silicon、macOS 14 以上、官方 Claude Code
與 Homebrew Python 3.13。使用 ad hoc 簽章，尚未 Apple 公證。解除安裝保留登入、
對話與私人復原紀錄；可使用 Homebrew 安裝；Homebrew 7 以上先信任此特定 cask。乾淨機器、真實模型
與互動無障礙驗證仍屬預覽版限制，詳見驗證紀錄。
