<div align="center">

<img src="docs/images/app-icon.png" width="88" alt="Claude Account Panel 圖示">

# Claude Account Panel

**你的 Claude Code 帳號，集中在一個選單列。**

用原生 macOS 面板查看額度、切換帳號，並替每個帳號安排獨立喚醒。

[![CI](https://github.com/liangyu-git/claude-account-panel/actions/workflows/ci.yml/badge.svg)](https://github.com/liangyu-git/claude-account-panel/actions/workflows/ci.yml)
[![macOS 14+](https://img.shields.io/badge/macOS-14%2B-111827?logo=apple&logoColor=white)](#開始使用)
[![Apple Silicon](https://img.shields.io/badge/Apple-Silicon-555555)](#開始使用)
[![Preview](https://img.shields.io/badge/version-0.3.7_preview-f59e0b)](#預覽版狀態)
[![MIT License](https://img.shields.io/badge/license-MIT-14b8a6)](LICENSE)

[開始使用](#開始使用) · [English](README.md) · [完整使用指南](docs/USAGE.zh-Hant.md) · [切換規則](docs/RULES.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/accounts-dark.zh-Hant.png">
  <img src="docs/images/accounts-light.zh-Hant.png" width="500" alt="原生帳號面板：整張橘色使用中帳號、分開的用量時段與重設時間，以及用量查詢冷卻狀態">
</picture>

<sub>實際 SwiftUI 介面，畫面中的帳號均為虛構資料。</sub>

</div>

## 終端機繼續開著，帳號交給面板選擇

平常使用優先帳號；有效用量達到設定門檻，就切到有額度的備用帳號。確認優先帳號重設，並經過設定的冷卻時間後，再自動切回。需要時也能直接手動指定。

開啟「**規則 → 較前順位可用時自動切回**」，拖曳排好順序，再按「**儲存並套用**」。使用第 3 順位時，第 2 順位恢復就先切回 2，第 1 順位恢復再切回 1。手動指定會暫停自動切回；既有安裝在啟用前保留原本的優先帳號策略。

**新的請求跟隨你的選擇；正在串流的回覆，繼續使用開始時的帳號。**

| 一眼看懂 | 由你控制 |
| --- | --- |
| **第一次就有引導** | 詢問是否沿用既有登入，再說明轉送規則、獨立喚醒與選用的終端機整合；五步進度、短轉場與儲存回饋讓進度清楚；可略過、接續或重看教學。 |
| **保留原狀態列** | 可選擇顯示 `profile:<帳號名稱>`，跟隨選取的連線帳號，同時保留原腳本、模型、上下文與費用顯示。 |
| **清楚的額度資訊** | 分別顯示 5 小時／7 天用量、重設時間與資料新鮮度，區分查詢限流與模型額度用完。 |
| **可預期的自動切換** | 拖曳排成 1、2、3…；較前順位恢復後逐級切回，搭配門檻、冷卻時間與新用量確認。 |
| **共用帳號選擇** | 已同意接管的本機 Claude Code 目錄，從下一次請求套用選擇；可隨時手動指定或恢復自動。 |
| **各帳號獨立喚醒** | 各帳號分開設定時間、星期、時區與喚醒內容。時間可輸入 9:00，排程略過時會顯示原因。 |
| **原生 macOS 體驗** | 從點擊圖示的螢幕彈出，不可拆離，自動調整尺寸，整張橘色卡片標示使用中的帳號。 |
| **自訂你的面板** | 深淺色、強調色、密度、已用／剩餘額度、選單列文字、通知、英文與繁體中文。 |

規則頁固定顯示「儲存並套用」、未儲存提示與已生效全域門檻。關閉面板或切換分頁仍保留本次 App 執行期間的草稿。

<details>
<summary>看看拖曳順位設定</summary>

<img src="docs/images/rules-ranked.zh-Hant.png" width="500" alt="三個虛構帳號的 1、2、3 順位、拖曳把手與固定儲存操作列">

</details>

## 開始使用

適用 **Apple Silicon、macOS 14 以上**。先安裝[官方 Claude Code](https://code.claude.com/docs/en/setup)；Homebrew 會自動安裝面板需要的 Python 執行環境。

```sh
brew install --cask liangyu-git/tap/claude-account-panel
```

完整名稱的安裝指令會加入公開 tap，並只信任這個 cask。安裝後，從「應用程式」開啟 **Claude Account Panel**，不需要 Xcode 或自行編譯。也可[直接下載 DMG／ZIP](https://github.com/liangyu-git/claude-account-panel/releases/tag/v0.3.7)。此預覽版使用 ad hoc 簽章；首次開啟可能需到「系統設定 → 隱私權與安全性 → 強制打開」允許後，才能使用 App 與命令列。

1. **跟著首次設定。** 先確認找到的本機設定目錄，再選擇是否匯入；登入與對話檔案保留原位。也可加入其他目錄，或透過官方 Claude Code 建立獨立登入。
2. **選擇參與的 session。** 按「設定轉送…」，勾選要接管的目錄，確認目的帳號與組織，再啟用共用轉送。
3. **調整規則。** 兩個用量時段的預設門檻均為 90%。可另外安排各帳號的喚醒；排程預設關閉，執行會消耗少量額度。
4. **選擇終端機顯示。** 可保留原狀態列，只把本工具的連線位址改為 `profile:<帳號名稱>`；原本沒有狀態列時，教學會詢問是否新增。預設全部不勾選。右上角「…」選單可重看或接續設定。

<details>
<summary>看看首次設定教學</summary>

<img src="docs/images/onboarding-import.zh-Hant.png" alt="首次匯入同意畫面" width="350">
<img src="docs/images/onboarding-statusline.zh-Hant.png" alt="選用的狀態列整合" width="350">

</details>

只接管你同意的設定目錄。更高優先序的環境／專案設定、SSH 遠端、Claude Desktop 與網頁可能使用其他連線。完整範圍與設定熱載入說明，請見[使用指南](docs/USAGE.zh-Hant.md#第一次使用)。

<details>
<summary><strong>從原始碼建置</strong></summary>

除了官方 Claude Code 與 Homebrew，還需 Xcode Command Line Tools：

```sh
brew install python@3.13
git clone https://github.com/liangyu-git/claude-account-panel.git
cd claude-account-panel
bash build.sh
open 'build/Claude Account Panel.app'
```

</details>

## 也有簡單的命令列

Homebrew 也會安裝 `claude-account`：

```sh
claude-account status
claude-account use Personal
claude-account auto
claude-account wake Personal
claude-account disable
```

從原始碼使用時，把 `claude-account` 換成 `python3.13 panelctl.py`。[完整指令與目錄選項 →](docs/USAGE.zh-Hant.md#終端機)

## 登入仍由 Claude Code 保管

- **官方登入同步。** 面板不直接讀取鑰匙圈，也不保存 OAuth／refresh token；驗證過的 access token 只留在服務記憶體。
- **本機控制。** 短控制請求與長串流使用分開且有限併發的 loopback listener，上游固定透過 TLS 連至 Anthropic。
- **身分變更需確認。** 既有目錄換成不同帳號或組織時，會先暫停供你確認；重複登入不會被算成額外額度。
- **設定可還原。** 停用時還原本工具持有的連線值；解除安裝保留登入、對話及私人復原資料，也保留其他 gateway 後來改動的路由。

信任範圍與復原方式列在[架構與安全文件](docs/ARCHITECTURE.md)。對話會使用面板所選帳號及其組織，混用個人與工作目錄前，請先確認這個範圍。

## 預覽版狀態

**0.3.7 為早期預覽版**，已提供 Homebrew 安裝及版本化 DMG／ZIP 下載。App 使用 ad hoc 簽章，**尚未 Apple 公證**；若第一次開啟被 macOS 擋住，可到「系統設定 → 隱私權與安全性 → 強制打開」允許這個 App。

預設每 120 秒向服務端查詢用量，模型回覆標頭可提早更新；面板每 3 秒讀取本機快取，並非服務端秒級推播。OAuth 用量與身分端點未來可能變更。

本機已通過 **166 個測試**，包含 **20 帳號共 24,000 次狀態轉換**及 **1,000 次順位重排／可用性模擬**，另有 **427 個螢幕定位斷言**、**40 個原生彈窗背景斷言**，以及兩個本機螢幕共 226 個原生開啟／實際頁面視口斷言。安裝包驗證涵蓋簽章、雜湊、cask 語法與掛載後的 DMG 內容，並有獨立視覺與靜態 UX 紀錄。乾淨機器的 Homebrew 安裝、真實模型對話及互動無障礙檢查，仍屬發布候選版驗證。[完整驗證紀錄 →](docs/VERIFICATION.md)

## 開發與貢獻

```sh
python3.13 -m unittest discover -s tests -t . -v
python3.13 scripts/verify-ui-contract.py
bash build.sh
```

Python 核心只用標準函式庫。預設測試使用虛構身分、假 CLI 與本機模擬伺服器，不消耗真實模型額度。

| 文件 | 內容 |
| --- | --- |
| [完整使用指南](docs/USAGE.zh-Hant.md) | 安裝、命令列、接管範圍、資料位置與解除安裝 |
| [切換規則](docs/RULES.md) | 優先序、門檻、重設確認、未知資料與排程 |
| [架構與安全](docs/ARCHITECTURE.md) | 認證、傳輸、儲存與復原 |
| [開發歷程](docs/DEVELOPMENT-HISTORY.md) | 復原原型的真實來源與公開版本的開發過程 |
| [驗證紀錄](docs/VERIFICATION.md) · [介面檢查](docs/UI-REVIEW.md) | 已完成的檢查與仍待互動驗證的範圍 |
| [使用者情境](docs/PRODUCT-JOURNEYS.md) | 首次使用、錯誤復原與預覽版限制 |
| [發布指南](docs/RELEASING.md) | 簽章預覽版、草稿 release 與 Homebrew tap |

歡迎貢獻與可重現的問題回報。請勿把真實憑證、帳號資料或對話放進 issue 與測試素材；開發規則見 [AGENTS.md](AGENTS.md)。

---

[MIT 授權](LICENSE)。本專案獨立開發，與 Anthropic 無從屬關係。Claude 與 Claude Code 名稱屬於各自權利人。
