# Releasing / 發布

The repository and release owner is **liangyu-git**. Do not globally switch a multi-account workstation's `gh` account. Scope this project's commands with the personal token in memory, never in files, command arguments, logs or Git:

```python
import os, subprocess
result = subprocess.run(["gh", "auth", "token", "--hostname", "github.com", "--user", "liangyu-git"], capture_output=True, text=True, check=True)
env = dict(os.environ, GH_TOKEN=result.stdout.strip())
subprocess.run(["gh", "api", "user", "--jq", ".login"], env=env, check=True)
```

The source repository is `liangyu-git/claude-account-panel`. Push reviewed source and the descriptive `history/` tags using the scoped personal identity above. Repository publication, versioned release publication and changes to `liangyu-git/homebrew-tap` are separate maintainer actions. The retrospective tags are provenance markers, not releases. Public previews start at 0.1.0.

## Prepare locally

1. Run the Python tests and Swift placement checks in the README. Build with `bash build.sh`.
2. Run `python3 scripts/package-release.py`. It prepares an ad hoc signed app, versioned Apple Silicon ZIP/DMG, `SHA256SUMS` and a SHA256-pinned cask in `dist/`. It never publishes.
3. Run `python3 scripts/verify-release.py` to verify signatures, bundle contents, checksums, cask version/hash and ZIP safety. Run `python3 scripts/audit-public.py --history` to scan tracked/untracked deliverable sources, complete Git history and package contents. Inspect any findings before release.
4. Inspect the actual native synthetic light/dark UI renders at 1x/2x, narrow dimensions and failure states. Regenerate when depicted behavior changes. Real desktop/account screenshots must not be committed.
5. Smoke-test installation on a clean Apple Silicon Mac with official Claude Code and Homebrew Python 3.13. Test first-run import/login, direct routing activation/deactivation, optional notifications/login item and Homebrew uninstall/restore. Mock tests and local package checks do not substitute for this clean-machine/provider test.

## Draft release and Homebrew

The release GitHub workflow is manually dispatched, owner-guarded, and creates a **draft prerelease**. It does not publish or change the tap. Review its generated assets and evidence first. After publication, copy `dist/claude-account-panel.rb` to `Casks/claude-account-panel.rb` in `liangyu-git/homebrew-tap`, review the cask diff, and run the tap's checks before committing that separate change. Never point the tap at draft/inaccessible assets.

The cask depends on `python@3.13`, preserves private state/profiles, and invokes restore-before-uninstall through that Python. It follows the existing codex-tally tap's ad hoc preview approach. A fully qualified install trusts only this cask; manual inspection commands can require an explicit cask-scoped trust step. No script disables Gatekeeper, removes quarantine or claims notarization.

## 繁體中文

此專案的 GitHub 操作使用 `liangyu-git`，不改整台電腦的預設 gh 帳號。上例只把指定帳號的權杖放在子程序記憶體環境，不輸出或存檔。

原始碼 repo 為 `liangyu-git/claude-account-panel`；以指定個人帳號推送審查過的主線與歷史標籤。公開原始碼、發布版本化安裝包與修改既有 tap 是分開的維護操作。`history/` 是事後復原來源的描述，不是正式 release，也不回填日期。

依序執行測試、建置、打包、安裝包驗證與完整歷史／個資掃描。準備出的 App／ZIP／DMG 使用 ad hoc 簽章，cask 鎖定 DMG 的 SHA256，仍需在乾淨的 Apple Silicon Mac 完成官方登入、模型轉送、通知、登入啟動與解除安裝還原的實測。

GitHub workflow 只能手動觸發，驗證 owner，建立草稿預發布；不會自動公開或修改 tap。確認並發布資產後，再把產生的 cask 放到既有 tap，以獨立變更審查。不要讓 cask 指向使用者還無法下載的草稿資產。
