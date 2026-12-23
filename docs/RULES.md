# Selection rules / 帳號選擇規則

Rules are validated together before any settings are saved. There is no executable expression language, cyclic rule graph or hidden precedence. Equal priorities use account ID order and produce a warning.

| Order | Rule | Meaning |
| --- | --- | --- |
| 1 | Routing consent | Only enabled source profiles with `routeSessions` can send requests through the shared route. |
| 2 | Valid identity | Source and destination must be verified subscriptions. Changed account/organization bindings require explicit review. |
| 3 | Provider block | A provider 429 cooldown or invalid login blocks selection, including a manual pin. |
| 4 | Manual mode | Pins the selected enabled account and overrides local soft thresholds. No automatic account failover. |
| 5 | Thresholds | Any applicable fresh window at or above its threshold blocks automatic selection. Account overrides replace global values. |
| 6 | Reset proof | A known reset deadline must pass, followed by a fresh observation in the new period or an explicit idle window. |
| 7 | Early or missing reset | Before the deadline, or without one, a newer fresh reading at or below threshold minus the re-entry margin also proves a reset. This covers provider reset vouchers, which clear usage but can keep the original deadline. |
| 8 | Missing usage | Never counts as spare capacity. The current verified account can be held or paused, according to preference. |
| 9 | Automatic return | Default: return to the eligible preferred account. Ranked mode: return to the first eligible higher rank. Both require automatic return and elapsed cooldown. |
| 10 | Fallback | After checking automatic return, keep a healthy current account; otherwise use fixed rank in ranked mode, or priority/headroom in preferred mode. Emergency failover ignores return cooldown. |

A new request captures its destination. A later click cannot change a running stream. Only a definite upstream 401/429 received before forwarding any response bytes can trigger a bounded automatic failover. Network timeouts, ambiguous disconnects, other error codes and partial streams are never replayed. Requests whose configuration changes during rejection handling require an explicit retry.

Multiple profile directories verified as the same account **and organization** share quota and provider cooldown. The most conservative enabled alias threshold applies; duplicate login aliases are never counted as extra capacity.

Increasing a soft threshold can explicitly relax an existing soft block. Lowering it takes effect on the next decision. A next period that also reaches threshold rolls the reset block forward. The re-entry margin must be below every global/overridden threshold. Disabling/removing the preferred or pinned account requires a valid replacement or an automatic/off configuration; complete edits fail with field-specific errors rather than partially saving.

Usage-query 429 is a separate monitor backoff, honoring Retry-After as seconds or HTTP date. It retains cached quota and never itself marks model quota exhausted. Login synchronization, wakeups and local refreshes do not bypass that backoff. Observations have per-window freshness and older responses cannot overwrite newer header readings.

Wakeup schedules use each profile's timezone and Monday=0 weekdays. Duplicate times are combined. A repeated DST local minute runs once, a nonexistent spring-forward minute is skipped, and missed times are not caught up. Claims are saved before a process starts and retained for 8 days. Manual and scheduled wakeups for one account cannot overlap; global concurrency is bounded. A slot skipped due to a busy worker may be retried within its minute, never after the minute has passed.

## Ranked return

`returnPolicy: "preferred"` preserves the existing default. `"priority"` selects
strict `(priority, account ID)` order, independently of the legacy preferred
field. Rank 3 can return to recovered rank 2 even while rank 1 remains blocked,
then to rank 1 when it recovers. Normal return respects the cooldown; emergency
failover does not. Eligibility, reset proof, aliases, exclusions and manual pins
are unchanged. A wall-clock reset without a fresh confirmation cannot trigger
return. If all ranks are unavailable, selection stays blocked.

Ranked return requires `fallbackPolicy: "priority"` and `returnAfterReset: true`;
conflicts are rejected. UI saves these together. The transient action field
`update-config.settings.accountOrder` must list every current ID exactly once and
cannot accompany full `accounts` replacement. Valid orders become zero-based
priorities in one validated revision; UI ranks display as 1, 2, 3…. The highest
enabled rank becomes the internal preferred account. Disabled positions are
retained, removed accounts disappear, and additions append. Reorders retain a
manual pin and never move an in-flight stream. Stale revisions or malformed
orders leave all settings intact. Equal numeric priorities supplied outside the
UI remain deterministic by account ID and produce the existing warning.

## Saving rule changes

Edits are drafts until **Save & apply** or **Command-S** succeeds. The fixed footer
stays visible while the form scrolls, marks unsaved changes, and shows saved global
thresholds separately from the edited values. Closing the panel or changing tabs
keeps the draft for this app session; quitting the app discards unsaved drafts.
Save failures and revision conflicts retain inputs. **Discard** explicitly reloads
the latest saved rules. Editing a 7-day threshold does not change the 5-hour
threshold, profile overrides, or provider-enforced limits.

## 繁體中文

設定會整份驗證後才儲存，沒有可執行運算式或循環規則。相同遞補順序以帳號 ID 決定，並顯示提醒。

優先序依次為：目錄同意接管 → 訂閱身分驗證 → 服務端限制 → 手動指定 → 個別／全域門檻 → 重設確認 → 未知用量策略 → 優先帳號切回冷卻 → 遞補排序。

手動指定只覆寫本機門檻，不會略過服務端限制或無效登入。已知重設時間必須經過，且取得新時段或明確尚未啟動的有效用量，才算可重新使用；未知用量不當成零。若使用重置優惠券提前重置，或沒有重設時間，較新的有效讀值
降到門檻減去緩衝（含）以下也算確認重設，不必等到原定時間。提高門檻可以明確放寬原本的本機封鎖。

同帳號、同組織的多個登入目錄共用額度與服務端暫停，採用已啟用別名中較保守的門檻。預設策略維持正常帳號，允許回到優先帳號；順位模式則允許任何較前順位恢復後切回。緊急備援不等待切回冷卻。進行中請求固定原帳號，部分串流、模糊斷線或逾時不重送；只有回覆任何位元組前的明確 401／429，才允許有限次自動備援。

查詢限流與對話限流分開處理，保留舊用量及時間，遵守 Retry-After。登入同步、喚醒與本機重新整理都不會略過查詢退避。每個用量時段各別判斷新鮮度，較舊回覆不能蓋掉較新的標頭讀值。

喚醒依各帳號時區、星期執行，先保存執行權利，重啟不重複，紀錄保留 8 天。DST 重複分鐘只執行一次，不存在的時間略過，錯過不補發。同帳號不重疊執行，總併發數有限。工作忙碌時可在同分鐘再嘗試，跨分鐘不補跑。


規則變更需按固定操作列的「儲存並套用」或 ⌘S，成功後才會生效。表單捲動時
操作列仍可見，並分開顯示「尚未儲存」與已生效全域門檻。關閉面板、切換分頁
保留本次 App 執行期間的草稿；結束 App 則不保留未儲存草稿。儲存失敗或版本
衝突會保留輸入；「還原修改」才會明確載入最新儲存設定。調整 7 天門檻不會
連帶改動 5 小時、帳號自訂門檻或服務端限制。

順位模式：在「規則」開啟「較前順位可用時自動切回」，拖曳排成 1、2、3… 後按
「儲存並套用」。使用 3 時，2 恢復先回 2，1 恢復再回 1；每次都需確認新用量、登入
及服務端狀態，並等待切回冷卻。固定順位與自動切回不可互相衝突；手動指定仍保持
鎖定。停用帳號保留位置但略過，新帳號排最後；重排需完整且不重複的 ID 清單，
過期版本或無效設定不會部分套用。預設 `returnPolicy` 仍為 `preferred`，
啟用順位後才改為 `priority`，不會自動改變既有使用者的切回策略。

The editor accepts one- or two-digit hours, including full-width numerals and
colons, and normalizes them to `HH:mm` before saving. Schedule times and the
latest outcome are displayed in the configured timezone. When an active usage
window causes a skip, the outcome names the reason.

喚醒編輯接受 `9:00` 與全形 `９：００`，儲存時統一成 `09:00`。排程與最近結果以
設定的時區顯示，已有使用時段而略過時會標明原因。
