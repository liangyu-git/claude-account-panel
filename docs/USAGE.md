# Usage guide

A native macOS menu-bar panel for Claude Code subscription profiles: usage, independent wakeup schedules, and one shared account selection for opted-in terminal sessions.

[繁體中文](../README.zh-Hant.md) · [Rules](RULES.md) · [Architecture & security](ARCHITECTURE.md) · [Development history](DEVELOPMENT-HISTORY.md) · [Releasing](RELEASING.md)

**0.3.6 is an early preview available through Homebrew and versioned DMG/ZIP downloads.** Apple Silicon, macOS 14+, official Claude Code, and Homebrew Python 3.13 are required. The preview is ad hoc signed, without Apple notarization.

![Native panel with fictional subscription profiles](images/accounts-light.png)

## What it does

- Clearly highlights the selected account with an orange card; shows separate 5-hour and 7-day quota, observation time, reset time and health.
- Supports up to 100 profiles, unique names/directories, priorities, global and per-account thresholds, and automatic return to a preferred account or each recovered higher rank after verified reset.
- Lets you manually select an account or resume automatic selection. Existing replies finish on their original account; subsequent requests use the new selection.
- Separates usage-lookup throttling, unavailable usage, provider cooldown, expired login, disabled profiles and changed identities.
- Gives each account its own wakeup times, weekdays, IANA timezone, model, prompt, timeout and skip-active-window preference. Wakeups use quota and start disabled.
- Customizes appearance, accent, orange/accent/neutral active highlighting, density, language, used/remaining quota, menu-bar metrics, dimensions, motion and opt-in notifications.

This is an independent tool. Authentication is delegated to official Claude Code. The panel never directly reads Keychain or saves OAuth/refresh tokens. The OAuth profile/usage endpoints are not a guaranteed public API and may change.

## Install the preview

Install [official Claude Code](https://code.claude.com/docs/en/setup) first. Requires Apple Silicon and macOS 14+; Homebrew installs Python automatically:

```sh
brew install --cask liangyu-git/tap/claude-account-panel
```

The fully qualified command adds the public tap and trusts only this cask. If another Homebrew command reports an untrusted cask, use `brew trust --cask liangyu-git/tap/claude-account-panel` and retry that command.

Open Claude Account Panel from Applications. [DMG/ZIP downloads](https://github.com/liangyu-git/claude-account-panel/releases/tag/v0.3.6) are also available.
If macOS blocks the first launch, use **System Settings → Privacy & Security → Open Anyway** for this app before using the app or its command line. Do not disable Gatekeeper or remove quarantine.

Source-build commands are on the [front page](../README.md#get-started).

## First use

The first launch opens a five-step guide: import, switching/routing, wakeups, terminal display and a saved-settings summary. Local suggestions only inspect bounded profile metadata; no credential file or Keychain entry is read. Import is opt-in and registers the existing directory in place. Official Claude Code verifies the subscription after import. New separate profiles use official sign-in.

Closing the panel preserves the last completed step. **Finish later** enters the normal panel without enabling untouched options; the **…** menu can resume or restart the guide. Existing installations with imported accounts keep their choices and can open the guide from that menu. Open at login is off for new installs until selected; existing preferences are preserved.

1. Add an existing profile, the default Claude profile, or a new separate profile. New profiles open official Claude sign-in. Imported profiles synchronize their existing subscription login.
2. Review each account's usage and identity. An API key login cannot become subscription quota.
3. In the profile editor, opt in the directories whose sessions may use the panel's shared selection, then choose **Enable routing**. Conversations from those directories will be sent through the selected account and its organization. Other providers/gateways are reported as a conflict and preserved.
4. Choose the preferred account and thresholds under Rules. The defaults are 90% for both windows, a 30-second return cooldown and 5-point re-entry margin.
5. Configure wakeups separately, then enable the global wakeup scheduler when wanted.
6. Optionally opt in each profile's terminal integration. The guide distinguishes an existing status line from adding a new one, and leaves both choices off by default. The final screen lists routing scope, scheduler status and terminal changes.

The guide has a five-step progress rail, directional step transitions and visible saving feedback. System or app reduced-motion settings make changes immediate. Content scrolls while the footer actions stay visible.

The panel is a non-detachable native popover on the display where you click its menu-bar icon. Escape, an outside click or another click on the icon dismisses it. It adapts to the display's menu bar, Dock and safe area. The first opening is placed before drawing; later openings retain native animation. The actual window and content viewport stay synchronized when data loads or dimensions change. Background monitoring and scheduling continue when you quit only the panel.

The panel checks usage every 2 minutes by default. **Rules → Check usage every** offers 2, 3, 5, 10, 15 or 30 minutes; other values from earlier versions become the next slower choice, and provider response headers can update usage sooner. The usage lookup has its own small budget, shared with Claude Code: about five lookups, then a refusal for about five minutes. After a refusal the panel doubles its interval, up to 5 minutes, and returns to your setting after 6 hours without another refusal. It looks again shortly after a quota reset. UI polling reads the local cache every 3 seconds. It is not a provider push feed, and parallel devices or requests can briefly exceed a local threshold. Query cooldown does not mean inference quota is exhausted. Refreshing or waking a profile never bypasses query backoff.

## Edit a wakeup schedule

Open **Wakeups → Edit schedule**. Enter 24-hour times such as `9:00`, `09:00`
or `９：００`, separated by commas or line breaks. Save sorts the times, combines
duplicates and stores `09:00`. An enabled schedule needs at least one time and
weekday. Invalid entries and service errors appear beside Save with the draft
still open.

The wakeup card shows scheduled times and the most recent result in the account's
timezone. `local` uses the Mac timezone. An existing 5-hour window can produce
“Wakeup skipped; window already active” at the scheduled time when skipping is
enabled. The master and per-account switches must both be on to run a schedule.

## Rank accounts by dragging

Open **Rules**, enable **Return to the highest available rank**, drag the handles
into order 1, 2, 3…, then choose **Save & apply** (or Command-S). Each row also has
**… → Move up / Move down**. Dragging changes only the draft. Disabled accounts
retain their position and are skipped; newly added accounts go to the end.

In automatic mode, if rank 3 is active and rank 2 recovers at 17:00, it returns
to rank 2; when rank 1 recovers at 20:00, it returns to rank 1. The time alone is
not enough: login and fresh quota must confirm availability for every applicable
window, with no provider pause. Polling/backoff and the return cooldown can delay
selection past the displayed reset time. If you redeem a Claude reset voucher,
the account becomes eligible as soon as a newer reading shows usage at or below
the threshold minus the re-entry margin, even if the displayed reset time is
unchanged. An unavailable rank is skipped. If the
active account runs out and no other has a fresh reading, the app uses the highest
rank whose last reading, at most 30 minutes old, was below every threshold. If none
qualifies, it reports the block instead of assuming unused capacity. After a service
restart, the selected account is kept for up to 30 seconds while its login is confirmed.

Up to 256 requests can stream at once across all routed sessions, so many agents
can run in parallel. Beyond that, new requests receive a retryable 503. Provider
rate limits still apply to the selected account.

Ranked mode uses fixed priority fallback and automatic return; conflicting
configuration is rejected together. Manual selection stays pinned until **Auto**
is selected. Existing streaming replies retain their original account. The
preferred-account policy remains the default for existing and new installations;
turn off ranked return to use its preferred/fallback controls again.

![Ranked rules with fictional accounts](images/rules-ranked.png)

## Save rule changes

In Rules, **Save & apply** remains visible below the scrolling form. An orange
**Changes not saved** message distinguishes edits from the **Saved globals** line.
Use the button or Command-S to apply them. Closing the popover and changing tabs
retain the draft for this app session; quitting the app does not save it. Failures
and concurrent-edit conflicts retain your input. Discard reloads saved settings.
Account-specific thresholds still override the saved global values.

![Unsaved 100% weekly draft with the saved 90% rule clearly shown](images/rules-save.zh-Hant.png)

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

## Claude Code status line

In **Accounts → … → Edit profile & wakeup → Profile**, choose **Show the selected profile**. With no existing status line, this creates only a `profile:<account display name>` label. With an existing command, a private adapter delegates to that exact command with its stdin, working directory and environment preserved. Its script file and other settings stay intact. Owned connection text is replaced; if it has no connection segment, the profile label is appended. Intentionally blank/hidden output remains hidden. Disabling or uninstalling restores the exact original `statusLine` object, including extra fields. Later changes by another tool are preserved and reported instead of overwritten.

The label follows the panel's selection for the next request. Replies already streaming retain the account they started with. It appears only for this app's owned route; monitoring, a different effective `ANTHROPIC_BASE_URL`, ignored user settings or a project status-line override can leave the original display in place. Source settings are never spoofed to influence another status-line script's billing logic. No usage API or model is called for a label update. Claude Code controls when to redraw; idle sessions update on their next status-line invocation. A local display heartbeat expires after 20 seconds without service updates, and an existing command is bounded to three seconds. Status-line scripts should render a text line; arbitrary formats and scripts depending on undocumented shell behavior need separate compatibility checks.

## Data and uninstall

Private state: `~/Library/Application Support/ClaudeAccountPanel/` (mode 0700, state files 0600). New managed profiles: `~/.claude-account-panel/profiles/`, deliberately outside the application data directory. Existing profiles stay where they are.

`claude-account disable` restores owned routing settings and leaves monitoring active. `claude-account uninstall` stops this app's LaunchAgents, restores owned routes and disables scheduling. Homebrew runs it before removing or upgrading the app; see below. For a manual/DMG install, run uninstall before deleting the app. Logins, conversations, existing user settings and restoration records are preserved. Changes another tool made to the gateway are retained. A failed restore blocks cleanup; preserve the private state and retry. Shutdown drains replies for up to 15 seconds, then closes remaining connections; interrupted streams are never replayed.

After `brew upgrade`, shared switching and scheduled wakeups return to their previous state the first time the panel opens, if that happens within 24 hours. Homebrew normally reopens a panel that was running; otherwise, or if macOS asks for approval first, open it yourself. Homebrew uses the same step for upgrades and removals, so reinstalling and opening the app within 24 hours of `brew uninstall` restores them too. Running `claude-account uninstall` yourself never does. A profile now controlled by another gateway is left alone, and switching stays off. Upgrades from 0.3.3 or earlier still need both switches enabled once by hand.

During `brew upgrade` (and `brew uninstall`), new requests first go directly to each session's own signed-in account, and the service stops only after the replies it is carrying have finished, up to 10 minutes. The terminal shows how many are left. Accounts do not switch and scheduled wakeups do not start during that wait. In its last two minutes the service refuses new requests, which Claude Code retries; replies still running at the end are closed. If you cancel the upgrade while it waits, routing returns by itself after about 15 seconds; reopen the panel if Homebrew closed it. A direct `claude-account uninstall`, and upgrades from 0.3.5 or earlier, wait only 15 seconds.

The service keeps the same local port across restarts and upgrades, so a session that was retrying can reconnect by itself once the service is back. If another program has taken that port, the service picks a new one; a session that still shows a refused connection then needs its last message sent again.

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
