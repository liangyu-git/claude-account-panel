<div align="center">

<img src="docs/images/app-icon.png" width="88" alt="Claude Account Panel icon">

# Claude Account Panel

**Your Claude Code accounts, one menu bar.**

Track quota, switch accounts, and schedule independent wakeups from a native macOS panel.

[![CI](https://github.com/liangyu-git/claude-account-panel/actions/workflows/ci.yml/badge.svg)](https://github.com/liangyu-git/claude-account-panel/actions/workflows/ci.yml)
[![macOS 14+](https://img.shields.io/badge/macOS-14%2B-111827?logo=apple&logoColor=white)](#get-started)
[![Apple Silicon](https://img.shields.io/badge/Apple-Silicon-555555)](#get-started)
[![Preview](https://img.shields.io/badge/version-0.3.2_preview-f59e0b)](#preview-status)
[![MIT License](https://img.shields.io/badge/license-MIT-14b8a6)](LICENSE)

[Get started](#get-started) · [繁體中文](README.zh-Hant.md) · [Usage guide](docs/USAGE.md) · [How switching works](docs/RULES.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/accounts-dark.png">
  <img src="docs/images/accounts-light.png" width="500" alt="Native account panel showing an orange active account, quota windows, reset times and a separate usage-query cooldown">
</picture>

<sub>Actual SwiftUI interface. All accounts shown are fictional.</sub>

</div>

## Keep the terminal open. Move the account selection here.

Use your preferred account by default. When a fresh quota reading reaches your threshold, switch to an eligible fallback. Return after a verified reset and the configured cooldown. Or choose an account yourself whenever you need to.

Enable **Rules → Return to the highest available rank**, drag accounts into order, then **Save & apply**. While using rank 3, return to rank 2 when it recovers, then rank 1. Manual selection pauses automatic return. Existing installations retain their preferred-account policy until ranked return is enabled.

**New requests follow your selection. Replies already streaming stay with the account they started on.**

| At a glance | In your control |
| --- | --- |
| **A guided first run** | Offer an existing login, then explain routing rules, independent wakeups and optional terminal integration. A five-step rail, short transitions and pending-action feedback keep progress clear. Skip, resume or reopen the tour. |
| **Your status line, preserved** | Optional `profile:<account name>` labels follow the selected route while keeping your script, model, context and cost display. |
| **Quota you can read** | Separate 5-hour and 7-day usage, reset times and freshness. Query throttling stays distinct from exhausted model quota. |
| **Visible rule saves** | A fixed Save & apply bar, unsaved-change feedback and saved global thresholds. Closing the panel keeps your draft for this app session. |
| **Predictable switching** | Drag accounts into rank 1, 2, 3…; return to each recovered higher rank, with thresholds, cooldown and fresh reset confirmation. |
| **One shared selection** | Opted-in local Claude Code profiles follow the panel on their next request. Manual selection and automatic mode are one click away. |
| **Independent wakeups** | Per-account times, weekdays and timezone, with flexible time entry and a visible result when the schedule is skipped. |
| **Native macOS feel** | A non-detachable menu popover on the clicked display, an unmistakable orange active account, and adaptive sizing. |
| **Make it yours** | Light/dark appearance, accent, density, used/remaining quota, menu-bar labels, notifications, English and Traditional Chinese. |

<details>
<summary>See drag-to-rank rules</summary>

<img src="docs/images/rules-ranked.png" width="500" alt="Three fictional accounts numbered 1, 2, 3 with drag handles and a fixed Save and apply footer">

</details>

## Get started

For **Apple Silicon · macOS 14+**. Install [official Claude Code](https://code.claude.com/docs/en/setup) first; Homebrew installs the panel's Python runtime automatically.

```sh
brew install --cask liangyu-git/tap/claude-account-panel
```

Homebrew adds the public tap and trusts only this cask. Open **Claude Account Panel** from Applications. No Xcode or source build is needed. You can also [download the DMG or ZIP](https://github.com/liangyu-git/claude-account-panel/releases/tag/v0.3.2). This ad hoc signed preview may need **System Settings → Privacy & Security → Open Anyway** on first launch, before using its command line.

1. **Follow the first-run guide.** Review the suggested local profile and choose whether to import it. Login and conversation files stay in place. You can add other profiles or sign in separately through official Claude Code.
2. **Choose which sessions participate.** Use **Set up routing…** to opt in profile directories, review the destination account/organization, and enable shared routing.
3. **Set your rules.** The default thresholds are 90% for both quota windows. Configure independent wakeups when wanted; they start disabled and consume a small amount of quota when run.
4. **Choose your terminal display.** Keep an existing status line and optionally replace this app's connection address with `profile:<account name>`. If no status line exists, the guide asks whether to add one. Everything starts unchecked. Reopen setup from the top-right **…** menu.

<details>
<summary>See the first-run guide</summary>

<img src="docs/images/onboarding-import.zh-Hant.png" alt="First-run import consent" width="350">
<img src="docs/images/onboarding-statusline.zh-Hant.png" alt="Optional status-line integration" width="350">

</details>

Only the profile directories you opt in are rerouted. Sessions with higher-priority environment/project settings, remote SSH hosts, Claude Desktop and web clients can use different connections. See the [usage guide](docs/USAGE.md#first-use) for scope and hot-reload details.

<details>
<summary><strong>Build from source</strong></summary>

Requires Xcode Command Line Tools in addition to official Claude Code and Homebrew:

```sh
brew install python@3.13
git clone https://github.com/liangyu-git/claude-account-panel.git
cd claude-account-panel
bash build.sh
open 'build/Claude Account Panel.app'
```

</details>

## A small command line, too

Homebrew also installs `claude-account`:

```sh
claude-account status
claude-account use Personal
claude-account auto
claude-account wake Personal
claude-account disable
```

From source, use `python3.13 panelctl.py` in place of `claude-account`. [All commands and profile options →](docs/USAGE.md#terminal-commands)

## Your login stays with Claude Code

- **Official login delegation.** The panel does not directly read Keychain or persist OAuth/refresh tokens. Verified access tokens stay in service memory.
- **Local controls.** Separate bounded loopback listeners keep account controls responsive while replies stream. The upstream host is fixed to Anthropic over TLS.
- **Explicit identity changes.** A profile that changes account or organization pauses for review. Duplicate logins do not become extra quota.
- **Reversible settings.** Disabling routing restores owned connection settings. Uninstall preserves logins, conversations and private recovery records, including when another gateway has changed the route.

Read the [architecture and security notes](docs/ARCHITECTURE.md) for the trust boundary and recovery behavior. Conversation routing uses the selected account and its organization, so review that scope before combining personal and work profiles.

## Preview status

**0.3.2 is an early preview**, available through Homebrew and as versioned DMG/ZIP downloads. The app is ad hoc signed and is **not Apple notarized**. If macOS blocks the first launch, use **System Settings → Privacy & Security → Open Anyway** for this app.

Usage polling defaults to 120 seconds; response headers can update quota sooner, and the panel reads the local cache every 3 seconds. This is not a provider push feed. OAuth usage/profile endpoints may change.

The local suite has **134 tests**, including **24,000 seeded transitions across 20 accounts** and **1,000 ranked reorder/eligibility scenarios**, plus **427 display-placement assertions**, **40 native popover surface assertions**, and real-window checks for cold opens, loaded content and the production view tree (226 assertions across two local displays). Package checks cover signatures, checksums, cask syntax, and the mounted DMG contents. Independent visual and static UX reviews are documented. A clean-machine Homebrew install, real-model round trip and interactive accessibility walkthrough remain release-candidate checks. [Verification details →](docs/VERIFICATION.md)

## Build, test, contribute

```sh
python3.13 -m unittest discover -s tests -t . -v
python3.13 scripts/verify-ui-contract.py
bash build.sh
```

The Python core uses the standard library. Default tests use fictional identities, a fake CLI and loopback servers, without consuming real model quota.

| Documentation | What you will find |
| --- | --- |
| [Usage guide](docs/USAGE.md) | Setup, CLI commands, routing scope, data locations and uninstall |
| [Selection rules](docs/RULES.md) | Precedence, thresholds, reset proof, stale data and wakeup scheduling |
| [Architecture & security](docs/ARCHITECTURE.md) | Authentication, transport, storage and recovery |
| [Development history](docs/DEVELOPMENT-HISTORY.md) | Honest provenance of recovered prototypes and the public implementation |
| [Verification](docs/VERIFICATION.md) · [UI review](docs/UI-REVIEW.md) | What was checked and what still needs interactive validation |
| [Product journeys](docs/PRODUCT-JOURNEYS.md) | First-run scenarios, recovery and preview limits |
| [Release guide](docs/RELEASING.md) | Signed previews, draft releases and the Homebrew tap |

Contributions and reproducible bug reports are welcome. Keep real credentials, account data and conversation content out of issues and fixtures. Contributor rules live in [AGENTS.md](AGENTS.md).

---

[MIT licensed](LICENSE). Independent project; not affiliated with Anthropic. Claude and Claude Code are names of their respective owners.
