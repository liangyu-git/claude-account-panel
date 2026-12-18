# Claude Account Panel contributors

- This is a standalone macOS project. Read `DESIGN.md` before UI changes.
- Keep runtime profiles, credentials, settings, logs, real account identifiers, and workstation paths out of Git and release artifacts.
- Authentication belongs to official Claude Code. Do not add direct Keychain readers or persist OAuth/refresh tokens.
- Default tests use synthetic accounts and local mock servers. Live model requests require explicit opt-in.
- A request keeps the account it started with; never replay a partially forwarded stream across accounts.
- Validate a complete configuration before persisting it. Report conflicts instead of partially applying settings.
- Account removal and application uninstall preserve Claude login profiles and conversation history.
- Update English/Traditional Chinese usage, rule, and release documentation when behavior changes.
- Releases are ad hoc signed previews unless real Developer ID/notarization evidence exists. Never disable Gatekeeper or strip quarantine.
- GitHub operations for this project use `liangyu-git`; publishing releases or updating the tap is a deliberate maintainer action.
