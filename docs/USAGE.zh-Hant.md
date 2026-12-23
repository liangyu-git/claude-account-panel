# 使用指南

原生 macOS 選單列面板，集中管理 Claude Code 訂閱帳號、用量、各別喚醒排程，以及已同意接管的終端 session 所使用的共用帳號。

[English](../README.md) · [規則](RULES.md) · [架構與安全](ARCHITECTURE.md) · [開發歷程](DEVELOPMENT-HISTORY.md) · [發布流程](RELEASING.md)

**0.3.4 是可透過 Homebrew 或 DMG／ZIP 安裝的早期預覽版。** 需要 Apple Silicon、macOS 14 以上、官方 Claude Code 與 Homebrew Python 3.13。App 使用 ad hoc 簽章，尚未經 Apple 公證。

<img src="images/accounts-dark.zh-Hant.png" width="500" alt="使用虛構帳號的深色原生面板">

## 功能

- 使用中的帳號以整張橘色底卡片標示，分別顯示 5 小時／7 天用量、觀察與重設時間。
- 最多 100 個設定目錄；支援優先帳號、遞補順序、全域及個別門檻，可選擇重設後回到優先帳號，或逐級回到已恢復的較前順位。
- 可手動指定或恢復自動。回覆中的請求保留原帳號，後續請求才套用新選擇。
- 區分用量查詢限流、資料過期、模型服務暫停、登入失效、帳號停用與登入身分變更。
- 各帳號獨立設定喚醒時間、星期、IANA 時區、模型、訊息、逾時及略過已啟動時段。喚醒會消耗少量額度，預設關閉。
- 可自訂深淺色、強調色、使用中底色、資訊密度、語言、已用／剩餘額度、選單列內容、尺寸、動態效果與通知。

這是獨立工具。登入交由官方 Claude Code 處理；面板不直接讀取鑰匙圈，不保存 OAuth 或 refresh token。用量及身分查詢所使用的 OAuth 端點不是保證穩定的公開 API，未來可能需要相容更新。

## 安裝預覽版

先安裝[官方 Claude Code](https://code.claude.com/docs/en/setup)。需要 Apple Silicon 與 macOS 14 以上；Python 由 Homebrew 自動安裝：

```sh
brew install --cask liangyu-git/tap/claude-account-panel
```

完整名稱的安裝指令會加入公開 tap，並只信任這個 cask。若其他 Homebrew 指令提示尚未信任，請先執行 `brew trust --cask liangyu-git/tap/claude-account-panel`，再重試該指令。

從「應用程式」開啟 Claude Account Panel。[DMG／ZIP 下載](https://github.com/liangyu-git/claude-account-panel/releases/tag/v0.3.4)亦可手動安裝。
若 macOS 擋住第一次開啟，請先到「系統設定 → 隱私權與安全性 → 強制打開」允許這個 App，再使用 App 或命令列；不要關閉 Gatekeeper 或移除 quarantine。

從原始碼建置的指令見[首頁](../README.zh-Hant.md#開始使用)。

## 第一次使用

第一次開啟會出現五步教學：匯入、切換／轉送、喚醒、終端機顯示、確認設定。只讀取有限的本機 profile 中繼資料來推薦目錄，不讀憑證檔或鑰匙圈；同意匯入後，直接沿用原目錄，不複製登入或對話，再由官方 Claude Code 確認訂閱登入。建立獨立目錄則使用官方登入流程。

教學提供五步進度、依方向切換的短轉場與儲存中的回饋；系統或 App 開啟「減少動態效果」時直接顯示完成狀態。內容可捲動，底部主要按鈕保持可見。

關閉面板會保留上次完成的步驟。「稍後再設定」會進入一般面板，尚未選用的功能維持關閉；右上角「…」可接續或從頭重看。已有匯入帳號的舊使用者保留原選項，可自行開啟教學。新安裝預設不隨登入開啟，直到使用者勾選；既有偏好維持原樣。

1. 新增既有目錄、Claude 預設目錄，或建立新的獨立目錄。新目錄會開啟官方登入；匯入的目錄會同步既有訂閱登入。
2. 確認帳號身分與用量。API key 登入不會被當成訂閱額度。
3. 在帳號設定勾選允許共用切換的目錄，再按「啟用轉送」。這些目錄的對話會傳送至目前選取的帳號及其組織；既有其他 gateway／provider 設定若衝突，會保留並提示。
4. 在規則選擇優先帳號及門檻。預設 5 小時／7 天均為 90%、切回冷卻 30 秒、重新選用緩衝 5 個百分點。
5. 各別設定喚醒，再依需要開啟全域喚醒排程。
6. 可選擇個別目錄的狀態列整合。教學會區分「保留既有狀態列」與「新增狀態列」，兩者都不會預先勾選；完成頁會列出轉送範圍、排程總開關與狀態列選擇。

面板會從點擊選單列圖示的螢幕彈出，不可拖曳或拆成獨立視窗，會預留選單列、Dock 與安全範圍。Esc、點外面或再次點圖示可關閉。只關閉面板時，背景服務仍繼續監控與執行排程。

預設每 120 秒向服務端查詢用量；模型回覆標頭可提早更新。面板每 3 秒讀取本機快取，並非服務端秒級推播。其他裝置或進行中的請求可能短暫超過本機門檻。「用量查詢暫時限流」不代表模型對話額度用完；重新整理、同步登入與喚醒都不會略過查詢退避。

## 編輯喚醒排程

到「喚醒 → 編輯排程」，可輸入 `9:00`、`09:00` 或 `９：００`，多筆用逗號或換行
分隔。儲存會排序、合併重複時間，並統一為 `09:00`。啟用排程至少要選一個時間和
一天；格式錯誤或儲存失敗會立刻顯示在儲存按鈕旁，保留編輯中的內容。

喚醒卡片以該帳號時區顯示排程與最近結果。`local` 代表 Mac 本地時間。開啟略過
選項時，若 5 小時時段已啟動，到了排程時間會顯示「已有使用時段，已略過喚醒」。
喚醒總開關與帳號排程都開啟後才會執行。

## 拖曳設定帳號順位

到「**規則**」開啟「**較前順位可用時自動切回**」，拖曳把手排成 1、2、3…，
再按「**儲存並套用**」或 ⌘S。每列「…」也有「往上移／往下移」。拖曳只改草稿；
關閉面板或換分頁保留本次 App 執行期間的修改，結束 App 不會自動儲存。
失敗或版本衝突會保留輸入，「還原修改」才載入已儲存設定。固定操作列會分開顯示
未儲存狀態與已生效全域門檻。停用帳號保留順位並略過，新帳號排到最後。

自動模式下，正在用第 3 順位，若第 2 順位於 17:00 恢復就先回到 2；第 1 順位
於 20:00 恢復再回到 1。並非時間一到就切換：必須確認登入正常、所有適用時段的新
用量均可用，且沒有服務端暫停；查詢頻率、查詢退避與切回冷卻都可能使切換稍晚。
使用 Claude 重置優惠券後，只要較新的用量降到門檻減去緩衝（含）以下，即使顯示的
重設時間沒變，也會視為已恢復。
不可用的順位會略過，全部不可用時會顯示受阻，不會把未知用量當成零。

所有接管的 session 合計最多可同時處理 256 個請求，可平行執行大量 agent。超過時新請求
會收到可重試的 503。所選帳號仍受服務端本身的速率限制。

順位模式固定依順位遞補並自動切回，衝突設定整份拒絕。手動指定保持原帳號，直到
選回「自動」。進行中的回覆維持原帳號。新舊安裝預設都保留優先帳號策略；關閉
順位切回後，可再調整優先帳號與遞補方式。個別門檻仍覆寫全域門檻。

<img src="images/rules-ranked.zh-Hant.png" width="500" alt="虛構帳號的拖曳順位與固定儲存操作列">

## 終端機

Homebrew 安裝會提供 `claude-account`。從原始碼使用時，將它替換為 `/opt/homebrew/opt/python@3.13/bin/python3.13 panelctl.py`：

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

## Claude Code 狀態列

到「帳號 → … → 編輯帳號與喚醒 → 帳號」選擇「顯示選取的 profile」。原本沒有狀態列時，只建立 `profile:<帳號顯示名稱>`；已有指令時，私人 adapter 會沿用原指令，保持 stdin、工作目錄與環境不變，不修改原腳本或其他設定。只替換本工具管理的連線文字；原本沒顯示連線時，加上 profile 標籤。刻意留空／隱藏的輸出仍維持隱藏。停用或解除安裝會還原完整的原始 `statusLine` 設定，包含額外欄位；其他工具後來的修改會保留並提示。

標籤跟隨面板為「下一個請求」選用的帳號，回覆中的請求仍使用原帳號。只標示本工具持有的連線；監控模式、不同的有效 `ANTHROPIC_BASE_URL`、忽略使用者設定，或專案另有狀態列時，可能維持原顯示。不會偽造來源環境來影響原腳本的費用判斷。更新標籤不呼叫用量 API 或模型。 Claude Code 決定更新時機；閒置的 session 會在下次呼叫狀態列時更新。本機服務停止更新超過 20 秒後，舊標籤失效；原指令最多執行三秒。支援一般文字狀態列；特殊輸出格式或依賴未公開 shell 行為的腳本，仍需個別相容性驗證。

新增帳號不會自動啟用共用轉送或喚醒，執行 `enable` 前需先在面板勾選各目錄。`export` 會輸出包含名稱、目錄路徑與喚醒訊息的設定，但排除本機控制與轉送識別；分享前請先檢查。帳號名稱需完全符合且無歧義。

共用切換只適用於有載入受管理 `ANTHROPIC_BASE_URL` 的本機 Claude Code session。Safe mode、忽略使用者設定、更高優先序的專案／環境認證、SSH 遠端、Desktop 與網頁可能使用其他連線。控制器會驗證呼叫端的訂閱身分，不會把 API key 請求默默轉用訂閱。如果使用的 Claude Code 版本沒有熱載入設定，請重新開啟 session。

## 資料與還原

私人狀態放在 `~/Library/Application Support/ClaudeAccountPanel/`，目錄權限 0700，檔案 0600。新建帳號目錄放在 `~/.claude-account-panel/profiles/`，與 App 資料目錄分開；既有目錄保留原位置。

`disable` 還原本工具持有的轉送設定，繼續監控。`uninstall` 停止本工具的 LaunchAgent、還原轉送並停用排程；Homebrew 移除或升級 App 前也會執行（見下段）。手動／DMG 安裝時，請先執行 uninstall 再刪除 App。登入、對話、其他設定及私人還原紀錄均保留。其他工具後來改動的 gateway 不會被覆蓋；還原失敗會阻擋清除，請保留資料並重試。服務關閉最多等待串流 15 秒，之後關閉剩餘連線，不會重送中斷的回覆。

執行 `brew upgrade` 後，只要在 24 小時內開啟面板，共用切換與喚醒排程會恢復成升級前的狀態，只恢復一次。原本開著的面板通常會由 Homebrew 重新開啟；若沒有，或 macOS 要求先允許，請自行開啟。Homebrew 的升級與移除使用同一個步驟，因此 `brew uninstall` 後 24 小時內重新安裝並開啟也會恢復；自行執行 `claude-account uninstall` 則不會。若設定目錄已由其他 gateway 接管，會保留對方設定並維持停用。從 0.3.3 或更早版本升級時，仍需手動開啟一次。

私人原型使用另一個帶空格的資料目錄 `Claude Account Panel` 與不同工作標籤；這個預覽版不會遷移、覆蓋或停止原型。匯入相同目錄前請先停用原型的轉送，預覽版會拒絕衝突的 gateway。開發時可使用隔離的虛構帳號與原型並行。

## 開發驗證

核心支援 Python 3.11 以上，安裝包固定使用 Homebrew Python 3.13。無第三方 Python 套件與 Docker 需求。

```sh
python3 -m unittest discover -s tests -t . -v
python3 scripts/verify-ui-contract.py
swiftc PanelPlacement.swift tests/PanelPlacementTests.swift -o /tmp/cap-placement-tests
/tmp/cap-placement-tests
bash build.sh
python3 scripts/package-release.py
python3 scripts/verify-release.py
```

測試使用虛構帳號、假 CLI 與本機模擬伺服器，不消耗真實模型額度。涵蓋多帳號轉換、規則衝突、頻繁切換、過期編輯、身分變更、撤銷登入、查詢／模型限流、DST／重啟、有限併發、gzip／chunk 輸入、串流與安全備援、設定還原。實際執行結果及尚未驗證的範圍列在[驗證紀錄](VERIFICATION.md)。

MIT 授權，產品名稱屬於各自權利人。

面板第一次顯示會先完成定位，後續開啟保留原生動畫。每次顯示均同步原生視窗與內容視口，並將整個視窗限制在選定螢幕內，避免資料載入、切換尺寸或重新開啟後出現頂部空白。


## 儲存規則變更

「規則」表單下方固定顯示「儲存並套用」，不必捲到底。橘色「尚未儲存變更」與
「已生效全域」分開顯示草稿與服務實際使用的門檻；按按鈕或 ⌘S 後才會生效。
關閉面板或切換分頁保留本次 App 執行期間的草稿，結束 App 不會自動儲存。
儲存失敗、版本衝突保留輸入；「還原修改」載入已儲存設定。個別帳號門檻仍優先。

![草稿 100% 與已生效 90% 明確分開顯示](images/rules-save.zh-Hant.png)
