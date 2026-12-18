# Development history and provenance

This Git repository was initialized after the private prototype was developed.
The early commits are **retrospective, sanitized imports** of recovered source
files. Their Git timestamps record import time, not the original development time.
No original Git history existed to preserve or backdate.

## Before the recoverable snapshots

1. Separate Claude Code configuration directories isolated two subscription logins.
2. A menu-bar controller added usage polling, per-account wakeup, and inference routing.
3. An initial direct-Keychain implementation caused repeated macOS authorization
   dialogs, including reports of more than fifty prompts after Always Allow.
   The monitor and startup jobs were stopped; routing was restored and the stuck
   SecurityAgent UI was terminated. The implementation was removed entirely.
4. Authentication was delegated to the already-installed official Claude Code CLI
   using a private loopback handshake. The handshake terminates locally before
   inference; it does not fabricate successful model replies. Tokens stay in memory.

The complete first Keychain-reading source snapshot was not retained. It is
therefore documented here rather than invented as a historical commit.

## Recovered prototype 1.0.1

The UI, build script, and README were recovered from a saved development snapshot.
Common backend/CLI/test files were recovered from the surviving working tree;
where an exact version-specific backend was unavailable, this is a common
post-Keychain-removal snapshot, not a claim of byte-identical historical recovery.
Private profile aliases, machine paths, and job identifiers were replaced with
examples. No credentials, account IDs, email addresses, live configuration,
or workstation screenshots were imported.

## Subsequent private iterations

- 1.0.2: explicit multi-display positioning, adaptive height, and a draggable panel.
- 1.0.3: user feedback restored a non-detachable native menu popover; usage-query
  HTTP 429 messaging was distinguished from inference quota exhaustion.
- 1.0.4: the active account gained a full orange surface and high-contrast badge.
- 1.0.5: removed the nested rounded background on macOS 26. The content background
  now fills the native popover, including the chevron, and AppKit alone clips the
  outer shape. This avoids the translucent strip above the header.

Private 1.0.x iteration labels were never public releases. The portable public
preview starts at 0.1.0. Later commits record the actual hardening and packaging
work performed in this repository.
