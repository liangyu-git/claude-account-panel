# Usage guide

A native macOS menu-bar panel for Claude Code subscription profiles: usage, independent wakeup schedules, and one shared account selection for opted-in terminal sessions.

[繁體中文](../README.zh-Hant.md) · [Rules](RULES.md) · [Architecture & security](ARCHITECTURE.md) · [Development history](DEVELOPMENT-HISTORY.md) · [Releasing](RELEASING.md)

**0.1.0 is an early preview available through Homebrew and versioned DMG/ZIP downloads.** Apple Silicon, macOS 14+, official Claude Code, and Homebrew Python 3.13 are required. The preview is ad hoc signed, without Apple notarization.

![Native panel with fictional subscription profiles](images/accounts-light.png)

## What it does

- Clearly highlights the selected account with an orange card; shows separate 5-hour and 7-day quota, observation time, reset time and health.
- Supports up to 100 profiles, unique names/directories, priorities, global and per-account thresholds, and automatic return to a preferred account after a verified reset.
- Lets you manually select an account or resume automatic selection. Existing replies finish on their original account; subsequent requests use the new selection.
- Separates usage-lookup throttling, unavailable usage, provider cooldown, expired login, disabled profiles and changed identities.
- Gives each account its own wakeup times, weekdays, IANA timezone, model, prompt, timeout and skip-active-window preference. Wakeups use quota and start disabled.
- Customizes appearance, accent, orange/accent/neutral active highlighting, density, language, used/remaining quota, menu-bar metrics, dimensions, motion and opt-in notifications.

This is an independent tool. Authentication is delegated to official Claude Code. The panel never directly reads Keychain or saves OAuth/refresh tokens. The OAuth profile/usage endpoints are not a guaranteed public API and may change.

## Install the preview

Install [official Claude Code](https://code.claude.com/docs/en/setup) first. Requires Apple Silicon and macOS 14+; Homebrew installs Python automatically:

```sh
brew tap liangyu-git/tap
# Homebrew 7+ only, once:
brew trust --cask liangyu-git/tap/claude-account-panel
brew install --cask claude-account-panel
```

Older Homebrew versions do not need the trust command. Once the tap is trusted, `brew install --cask liangyu-git/tap/claude-account-panel` also works directly.

Open Claude Account Panel from Applications. [DMG/ZIP downloads](https://github.com/liangyu-git/claude-account-panel/releases/tag/v0.1.0) are also available.
If macOS blocks the first launch, use **System Settings → Privacy & Security → Open Anyway** for this app before using the app or its command line. Do not disable Gatekeeper or remove quarantine.

Source-build commands are on the [front page](../README.md#get-started).

## First use

1. Add an existing profile, the default Claude profile, or a new separate profile. New profiles open official Claude sign-in. Imported profiles synchronize their existing subscription login.
2. Review each account's usage and identity. An API key login cannot become subscription quota.
3. In the profile editor, opt in the directories whose sessions may use the panel's shared selection, then choose **Enable routing**. Conversations from those directories will be sent through the selected account and its organization. Other providers/gateways are reported as a conflict and preserved.
4. Choose the preferred account and thresholds under Rules. The defaults are 90% for both windows, a 30-second return cooldown and 5-point re-entry margin.
5. Configure wakeups separately, then enable the global wakeup scheduler when wanted.

The panel is a non-detachable native popover on the display where you click its menu-bar icon. Escape, an outside click or another click on the icon dismisses it. It adapts to the display's menu bar, Dock and safe area. Background monitoring and scheduling continue when you quit only the panel.

Usage polling defaults to 120 seconds; provider response headers can update it sooner. UI polling reads the local cache every 3 seconds. It is not a provider push feed, and parallel devices or requests can briefly exceed a local threshold. Query cooldown does not mean inference quota is exhausted. Refreshing or waking a profile never bypasses query backoff.

## Terminal commands

The Homebrew cask exposes `claude-account`. From source, prefix commands with `/opt/homebrew/opt/python@3.13/bin/python3.13 panelctl.py` instead:

```sh
claude-account status
claude-account add Personal --profile "$HOME/.claude-personal"
claude-account add Work --default-profile
claude-account login Personal
claude-account sync Personal
claude-account use Personal
claude-account auto
claude-account wake Personal
claude-account disable
claude-account uninstall
```

Adding a profile does not enable shared routing or wakeups. Set per-profile routing consent in the panel before `enable`. `export` prints settings, including labels, profile paths and wakeup prompts, but excludes local control/relay capabilities. Review exports before sharing. Account names are exact and must be unambiguous.

Shared selection applies to Claude Code sessions that load the managed `ANTHROPIC_BASE_URL`. Safe mode, ignored user settings, project/environment authentication overrides, remote SSH hosts, Desktop and web clients can have different routes. The controller checks the calling subscription identity; it does not silently charge API-key requests to a subscription. Restart a session if your installed Claude Code version does not hot-reload the setting.

## Data and uninstall

Private state: `~/Library/Application Support/ClaudeAccountPanel/` (mode 0700, state files 0600). New managed profiles: `~/.claude-account-panel/profiles/`, deliberately outside the application data directory. Existing profiles stay where they are.

`claude-account disable` restores owned routing settings and leaves monitoring active. `claude-account uninstall` stops this app's LaunchAgents, restores owned routes and disables scheduling. Homebrew runs it before removing the app. For a manual/DMG install, run uninstall before deleting the app. Logins, conversations, existing user settings and restoration records are preserved. Changes another tool made to the gateway are retained. A failed restore blocks cleanup; preserve the private state and retry. Shutdown drains replies for up to 15 seconds, then closes remaining connections; interrupted streams are never replayed.

The private prototype used a different directory (`Claude Account Panel`, with spaces) and different job labels. This preview does not migrate, overwrite or stop it. Disable the prototype's routing before importing the same profiles into the public preview; gateway conflicts are intentionally rejected. Development can run alongside it using isolated synthetic profiles.

## Develop and verify

Python 3.11+ is supported by the source core; packaged installs explicitly use Homebrew Python 3.13. No third-party Python packages or Docker are needed.

```sh
python3 -m unittest discover -s tests -t . -v
python3 scripts/verify-ui-contract.py
swiftc PanelPlacement.swift tests/PanelPlacementTests.swift -o /tmp/cap-placement-tests
/tmp/cap-placement-tests
bash build.sh
python3 scripts/package-release.py
python3 scripts/verify-release.py
```

Tests use fictional identities, a fake CLI and local mock servers. They cover multi-account transitions, invalid/conflicting rules, rapid switching, stale editors, identity changes, revocation, independent query/provider throttles, DST/restarts, bounded controls/streams, gzip/chunk framing, safe failover and restoration. They do not consume real model quota. See [verification evidence](VERIFICATION.md) for the actual runs and limits of validation.

MIT licensed. Product names belong to their respective owners.
