# Architecture and security / 架構與安全

```mermaid
flowchart LR
    UI[Native non-detachable menu popover] --> Control[Loopback control listener]
    CLI[claude-account] --> Control
    Sessions[Opted-in Claude Code sessions] --> Relay[Separate bounded relay listener]
    Control --> Core[Validated settings + deterministic rules]
    Relay --> Core
    Core --> Auth[Official Claude CLI delegation]
    Auth --> Bootstrap[One-time local bootstrap ticket]
    Bootstrap --> Control
    Auth --> Profile[TLS identity verification]
    Core --> Usage[TLS usage lookup + independent backoff]
    Relay --> API[Fixed Anthropic TLS endpoint]
    Core --> Wake[Per-profile bounded wakeup processes]
```

The SwiftUI UI polls cached state; it never reads credentials. The Python standard-library service separates control capacity from long inference streams. Both listeners bind only `127.0.0.1`, with exact Host validation, no browser Origin, private independent control/relay capabilities and closed connections. Bootstrap tickets share the short control listener so streams cannot starve login delegation.

A source profile has its own capability-bearing route URL and must explicitly opt into sharing. Its incoming subscription identity must match that profile's verified principal; x-api-key requests are rejected. The upstream host is fixed in code, outbound connections use standard TLS verification, and only supported messages/count-token endpoints are relayed. Requests to local `/api/hello` are compatibility health checks. Caller authorization is replaced with the selected verified subscription; only account metadata and organization headers are rewritten. Prompts, tools, messages and session IDs are not rewritten. Control capabilities, cookies, API keys and hop-by-hop headers are not forwarded upstream.

Authentication uses `claude auth status --json` and official Claude Code in a private working directory. An ephemeral 0600 settings **file**, whose filename alone appears in process arguments, points the CLI at a one-time random local bootstrap ticket. The local handler captures a subscription access token in memory and returns an explicit error before any inference; it never fabricates model success. Native metadata and the TLS profile response must agree. A persisted account/organization binding prevents silently replacing a profile's identity. Acceptance names the exact pending principal to prevent stale approvals.

OAuth/refresh tokens are never persisted or logged. Captured access tokens have a bounded memory cache. Temporary profile-lookup failures retain an unverified token in memory for up to five minutes, with delayed profile-only retries; they do not relaunch the CLI repeatedly. Definite failures pause synchronization, including across service restarts, until explicit action. Official Claude Code remains responsible for its own Keychain access and token refresh. No direct Keychain or SecurityAgent reader exists in the app.

Settings use an optimistic revision, whole-config validation, process/file locks and private fsync/replace writes. Profile edits are journaled before modification, reject symlinks/other gateways/auth overrides, preserve unrelated keys and restore only exact owned values. Partial operations attempt rollback; interrupted activation/restoration is recovered on startup. Multiple filesystem files are **not one atomic filesystem transaction**: persistent I/O failures can leave restoration pending. Keep the private recovery records until restore succeeds. Uninstall fails if restoration cannot finish, and never deletes login profiles or conversations.

Homebrew runs one uninstall step for upgrades and removals and does not say which. That step passes `--resume-on-reopen`, which records only which of the two switches (routing, scheduling) were on, after routes are restored. The next service start within 24 hours applies the record through normal validation and deletes it. Expired, future-dated or damaged records are discarded. Per-profile consent is never changed, and an uninstall without the flag deletes the record.

Network/process waits are outside the global state lock. Background queues, cold auth synchronizations, streams, request size, decoded gzip size, chunk count, header size and wakeup processes are bounded. Late results carry profile generation checks. A stream keeps its selected identity, and ambiguous/partial failures are never retried. Shutdown waits up to 15 seconds for streams before closing them and restoring routes.

A quota block is deleted once a newer reading proves the reset. Keeping it and re-evaluating it each time made it return whenever that reading went stale, so an idle account switched away and back. A block without such proof stays, even past its deadline.

Three rules keep unknown state from causing a wrong decision. A spare account whose last reading is stale but at most 30 minutes old and below every threshold may be used when the only alternative is refusing the request; a provider 429 still fails over. A lookup refusal doubles the lookup interval up to 5 minutes for the next 6 hours. After a restart, the selected account is held for up to 30 seconds while its previously verified login is confirmed, unless that login fails or its quota is blocked.

The Homebrew step first drains the service through the authenticated control action `drain`. The first call restores routes, so sessions move to their own gateway, while requests that still arrive are served. Requests are admitted, and the idle check closes admission, under one lock, so no reply can start between that check and the stop. Admission also closes after 8 minutes of the 10-minute limit. The caller renews a 15-second lease; if it disappears, the service reopens and reapplies its routes, or turns routing off if another gateway has claimed a profile. If draining fails, the step falls back to the 15-second shutdown wait.

Both listeners reuse the ports in the previous `connection.json`, so route URLs stay valid for clients that retry across a restart. A port that already accepts connections is left to its owner, because macOS allows a loopback bind to shadow a wildcard listener. Login states that clear by themselves (synchronization or identity lookup in progress, shutdown) return a retryable 503 with `Retry-After`; only states that need user action return 401.

The threat boundary is the current macOS user: another process running as that user can read their private state and control their Claude settings. This is not a multi-user network service. Events contain routing/status codes, not conversation bodies. State may contain local profile paths, account email/organization labels, quota and reset times; exports disclose paths/labels and omit capabilities. The history and packages must be scanned before release.

First-run setup persists completion and the last completed step in validated
configuration. Discovery is bounded and read-only; importing registers a profile
without copying credentials or conversation files. Routing, scheduling,
per-profile terminal labels and opening at login remain separate choices.

Optional status-line adapters live in private state outside the app bundle.
Ownership records preserve the original `statusLine` object. The adapter executes
the existing command with unchanged stdin/cwd/environment, then rewrites owned
endpoint text or appends a profile label. Display snapshots contain a name and
route hashes, never relay capabilities. Heartbeats expire stale snapshots;
original commands have bounded execution. Edits preflight destinations and
attempt rollback of both terminal and routing fields on failed config commits.
Startup reconciles leftover owned wrappers against saved consent; uninstall
restores them. Persistent I/O failures require keeping recovery records and
retrying; multiple files are not one atomic filesystem transaction.

## 繁體中文

首次設定的進度與完成狀態會通過設定驗證後儲存。偵測只讀取有限的本機中繼
資料；匯入沿用原目錄，不複製登入或對話。轉送、排程、狀態列與登入啟動各自選用。
狀態列 adapter 放在私人資料夾，保留原指令、stdin、工作目錄與環境，只改持有的
連線文字或加上 profile 標籤；顯示快照只有名稱與連線雜湊，不含轉送權限值。
服務狀態有到期時間，原指令有執行上限；設定失敗會嘗試一起還原狀態列與路由。
持續 I/O 失敗時需保留私人復原資料並重試，不宣稱多個檔案是單一原子交易。

SwiftUI 只讀本機快取，不接觸憑證。背景服務把短控制請求與長串流分到不同、有限併發的 loopback listener，避免串流佔滿後無法切換帳號。控制與轉送識別獨立，只接受正確 Host 與非瀏覽器來源。

每個來源設定目錄需明確同意接管，呼叫端訂閱身分必須符合該目錄已驗證的帳號與組織。API key 請求會拒絕；上游固定為 Anthropic TLS 主機，只轉送支援的模型／token 計數端點。只更換認證及帳號／組織識別，不更改提示詞、工具或對話。

認證交由官方 CLI，透過權限 0600 的暫存設定檔與一次性本機票券取得記憶體中的 access token，並在本機結束同步請求，不執行模型推論。程序參數只有檔名，不含權杖或共用轉送識別。官方 metadata 與 TLS 身分查詢需一致；既有帳號／組織綁定變更時要求確認特定新身分。失敗停止自動重試；暫時身分查詢失敗只在五分鐘記憶體期限內重試查詢，不重開 CLI。

設定整份驗證、帶版本控制，使用私人檔案與日誌。還原只處理仍由本工具持有的連線值，保留其他變更。多個檔案無法組成單一原子交易；若持續 I/O 失敗，需保留私人復原資料並重試，解除安裝會阻擋清除。登入與對話不會刪除。Homebrew 升級與移除共用同一步驟，會以 `--resume-on-reopen` 只記錄切換與排程是否開啟；24 小時內下次啟動時經正常驗證恢復一次並刪除紀錄，過期或損壞則捨棄，不更改各目錄的同意設定。

這是目前 macOS 使用者的本機工具，不是多人網路服務。同使用者程序本來就可能讀到其私人設定。狀態可包含本機路徑、電子郵件／組織、額度與時間；事件不保存對話，匯出排除控制識別但包含路徑／標籤。發布前需掃描完整 Git 歷史與安裝包。

## Ranked account edits

The store-owned rule draft holds a complete stable-ID order. Native drag payloads
are scoped to this process and a per-drag nonce; foreign, stale, oversized or
removed-target payloads are ignored. A drop or move menu changes only the draft.
Save sends the full order with the expected settings revision. The backend rejects
incomplete/duplicate/unknown IDs and validates the proposed policy and canonical
priorities before writing. Ranked selection reuses existing freshness, reset,
identity, shared-quota and provider-pause checks; transport stream pinning is
unchanged. The default policy remains preferred-only.

順位草稿保存在 store，以穩定 ID 排序；拖曳資料限制在本程序並驗證單次 nonce，
外來、過期、過大或已移除目標不套用。放下或選單移動只更新草稿。儲存帶完整順序
與設定版本，後端整份驗證後才寫入；順位選擇沿用新鮮度、重設、身分、共用額度與
服務端暫停判斷，既有串流固定帳號的行為不變，預設仍使用優先帳號策略。
