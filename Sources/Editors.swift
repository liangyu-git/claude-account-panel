import AppKit
import SwiftUI

struct AccountEditor: View {
    @ObservedObject var store: PanelStore
    @EnvironmentObject var layout: PanelLayout
    @Environment(\.dismiss) private var dismiss
    @State private var draft: AccountConfig
    @State private var revision: Int
    @State private var times: String
    @State private var page = "profile"
    @State private var saving = false
    @State private var saveError: String?
    init(store: PanelStore, account: Account, initialPage: String = "profile") {
        self.store = store
        _draft = State(initialValue: account.config)
        _revision = State(initialValue: store.state?.revision ?? 0)
        _times = State(initialValue: account.config.wakeup.times.joined(separator: ", "))
        _page = State(initialValue: initialPage)
    }
    var p: Preferences { store.p }
    var body: some View {
        VStack(spacing: 0) {
            HStack { Text(p.text("Account settings", "帳號設定")).font(.headline); Spacer(); Button(p.text("Cancel", "取消")) { dismiss() }.disabled(saving) }.padding(18)
            Picker(p.text("Section", "分頁"), selection: $page) { Text(p.text("Profile", "帳號")).tag("profile"); Text(p.text("Wakeup", "喚醒")).tag("wakeup") }.pickerStyle(.segmented).labelsHidden().padding(.horizontal, 18)
            Form {
                if page == "profile" {
                    Section {
                        TextField(p.text("Name", "名稱"), text: $draft.name)
                        TextField(p.text("Menu label", "選單列縮寫"), text: $draft.shortLabel)
                        Toggle(p.text("Enabled", "啟用帳號"), isOn: $draft.enabled)
                        if store.state?.returnPolicy != "priority" {
                            Stepper(p.text("Priority: \(draft.priority)", "遞補順序：\(draft.priority)"), value: $draft.priority, in: 0...1000)
                        } else { Text(p.text("Drag account ranks in Rules.", "到「規則」拖曳調整帳號順位。")).font(.caption).foregroundStyle(.secondary) }
                        Picker(p.text("Color", "帳號顏色"), selection: $draft.color) { ForEach(["mint", "blue", "violet", "amber", "rose", "slate"], id: \.self) { Text(p.colorName($0)).tag($0) } }
                    }
                    Section(p.text("Shared session routing", "共用帳號切換")) {
                        Toggle(p.text("Route sessions from this profile", "讓這個目錄的 session 使用共用選取帳號"), isOn: $draft.routeSessions)
                        Text(p.text("When routing is enabled, conversations from this profile are sent using the account selected in the panel, including its organization. Review company policies before combining profiles.", "啟用轉送後，此目錄的對話會使用面板選取的帳號，並傳送至該帳號所屬組織。混用帳號前請確認公司的使用規定。"))
                            .font(.caption).foregroundStyle(.secondary)
                        Text(draft.configDir ?? p.text("Default Claude profile", "Claude 預設設定目錄")).font(.caption.monospaced()).textSelection(.enabled)
                    }
                    Section(p.text("Threshold overrides", "個別門檻覆寫")) {
                        Toggle(p.text("Custom 5-hour threshold", "自訂 5 小時門檻"), isOn: Binding(get: { draft.thresholdFiveHour != nil }, set: { draft.thresholdFiveHour = $0 ? store.state?.thresholdFiveHour ?? 90 : nil }))
                        if draft.thresholdFiveHour != nil { Stepper("\(draft.thresholdFiveHour ?? 90)%", value: Binding(get: { draft.thresholdFiveHour ?? 90 }, set: { draft.thresholdFiveHour = $0 }), in: 1...100) }
                        Toggle(p.text("Custom 7-day threshold", "自訂 7 天門檻"), isOn: Binding(get: { draft.thresholdSevenDay != nil }, set: { draft.thresholdSevenDay = $0 ? store.state?.thresholdSevenDay ?? 90 : nil }))
                        if draft.thresholdSevenDay != nil { Stepper("\(draft.thresholdSevenDay ?? 90)%", value: Binding(get: { draft.thresholdSevenDay ?? 90 }, set: { draft.thresholdSevenDay = $0 }), in: 1...100) }
                    }
                    Section(p.text("Claude Code status line", "Claude Code 狀態列")) {
                        Toggle(p.text("Show the selected profile", "顯示選取的 profile"), isOn: Binding(get: { draft.statusLineEnabled ?? false }, set: { draft.statusLineEnabled = $0 }))
                        Text(p.text("Keeps your existing script, model, context and cost display. Replaces this app's connection address with profile:<account name>, or adds the label. With no existing status line, creates just the profile label. Disabling restores the original setting.", "保留既有腳本、模型、上下文與費用顯示，只把本工具的連線位址改為 profile:<帳號名稱>，或加上標籤。原本沒有狀態列時，只新增 profile 標籤。關閉後還原原設定。"))
                            .font(.callout).foregroundStyle(.secondary)
                    }
                } else {
                    Section {
                        Toggle(p.text("Enable this schedule", "啟用此帳號排程"), isOn: $draft.wakeup.enabled)
                        TextField(p.text("Times (24-hour)", "時間（24 小時制）"), text: $times, prompt: Text("9:00, 14:30"), axis: .vertical).lineLimit(1...3)
                        Text(p.text("Separate times with commas or line breaks.", "多個時間可用逗號或換行分隔。")).font(.caption).foregroundStyle(.secondary)
                        TextField(p.text("Timezone (local or IANA)", "時區（local 或 IANA 名稱）"), text: $draft.wakeup.timeZone)
                        if let zone = WakeupTime.zoneLabel(draft.wakeup.timeZone.trimmingCharacters(in: .whitespacesAndNewlines), chinese: p.isChinese) {
                            Text(zone).font(.caption).foregroundStyle(.secondary)
                        }
                        HStack(spacing: 4) {
                            ForEach(0..<7) { day in
                                let name = p.isChinese ? ["一", "二", "三", "四", "五", "六", "日"][day] : ["M", "T", "W", "T", "F", "S", "S"][day]
                                Toggle(name, isOn: Binding(get: { draft.wakeup.weekdays.contains(day) }, set: { enabled in draft.wakeup.weekdays.removeAll { $0 == day }; if enabled { draft.wakeup.weekdays.append(day) } })).toggleStyle(.button)
                            }
                        }
                        Toggle(p.text("Skip an already-started window", "已有使用時段時略過"), isOn: $draft.wakeup.skipActiveWindow)
                        TextField(p.text("Model", "模型"), text: $draft.wakeup.model)
                        TextField(p.text("Wakeup message", "喚醒訊息"), text: $draft.wakeup.prompt, axis: .vertical).lineLimit(2...4)
                        Stepper(p.text("Timeout: \(draft.wakeup.timeoutSeconds)s", "逾時：\(draft.wakeup.timeoutSeconds) 秒"), value: $draft.wakeup.timeoutSeconds, in: 5...120)
                        Text(p.text("Uses the official CLI and a small amount of this account's quota. Repeated DST times run once; missed times are skipped.", "使用官方 CLI，會消耗此帳號少量額度。日光節約重複的時間只執行一次，錯過的時間不補發。"))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
            }.formStyle(.grouped).disabled(saving)
            VStack(alignment: .leading, spacing: 8) {
                if let saveError {
                    Label(saveError, systemImage: "exclamationmark.circle").font(.callout).foregroundStyle(.red)
                        .fixedSize(horizontal: false, vertical: true)
                }
                HStack {
                    Button(p.text("Reload saved settings", "重新載入已儲存設定")) {
                        if let account = store.state?.accounts.first(where: { $0.id == draft.id }) {
                            draft = account.config
                            revision = store.state?.revision ?? revision
                            times = draft.wakeup.times.joined(separator: ", ")
                            saveError = nil
                        }
                    }.buttonStyle(.borderless).disabled(saving)
                    Spacer()
                    Button(saving ? p.text("Saving…", "儲存中…") : p.text("Save", "儲存")) { save() }.buttonStyle(.borderedProminent).disabled(saving)
                }
            }.padding(18)
        }.frame(width: min(500, max(320, layout.size.width - 20)), height: min(650, max(350, layout.size.height - 24)))
        .interactiveDismissDisabled(saving)
    }
    private func save() {
        guard !saving else { return }
        saveError = nil
        var proposed = draft
        do {
            proposed.wakeup.times = try WakeupTime.parse(times, enabled: draft.wakeup.enabled, weekdays: draft.wakeup.weekdays)
        } catch {
            page = "wakeup"
            saveError = (error as? WakeupTime.InputError)?.message(chinese: p.isChinese)
                ?? p.text("Check the wakeup times.", "請檢查喚醒時間。")
            return
        }
        proposed.wakeup.timeZone = proposed.wakeup.timeZone.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let state = store.state, state.accounts.contains(where: { $0.id == draft.id }) else {
            saveError = p.text("This account was removed. Your draft was kept.", "此帳號已被移除，已保留目前輸入。")
            return
        }
        let accounts = state.accounts.map { $0.id == proposed.id ? proposed.payload : $0.config.payload }
        saving = true
        store.save(["accounts": accounts], revision: revision, onError: { saveError = $0 }) { success in
            saving = false
            if success { dismiss() }
        }
    }
}

struct AddAccountView: View {
    @ObservedObject var store: PanelStore
    @EnvironmentObject var layout: PanelLayout
    @Environment(\.dismiss) private var dismiss
    @State private var name = ""
    @State private var path = ""
    @State private var mode = "new"
    @State private var saving = false
    var p: Preferences { store.p }
    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text(p.text("Add a Claude account", "加入 Claude 帳號")).font(.title3.bold())
            TextField(p.text("Display name", "顯示名稱"), text: $name).textFieldStyle(.roundedBorder)
            Picker(p.text("Login profile", "登入設定目錄"), selection: $mode) {
                Text(p.text("Create a separate profile", "建立獨立設定目錄")).tag("new")
                Text(p.text("Use the default Claude profile", "使用 Claude 預設設定目錄")).tag("default")
                Text(p.text("Import an existing directory", "匯入既有設定目錄")).tag("existing")
            }
            if mode == "existing" {
                HStack {
                    TextField(p.text("Absolute profile directory", "完整設定目錄路徑"), text: $path).textFieldStyle(.roundedBorder)
                    Button(p.text("Choose…", "選擇…")) {
                        let panel = NSOpenPanel(); panel.canChooseDirectories = true; panel.canChooseFiles = false; panel.allowsMultipleSelection = false
                        if panel.runModal() == .OK { path = panel.url?.path ?? path }
                    }
                }
            }
            Text(p.text("Sign in through official Claude Code. Login credentials and conversations stay in that profile; shared routing and wakeups begin disabled.", "透過官方 Claude Code 登入。登入與對話保留在各自目錄，共用轉送與喚醒預設關閉。"))
                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack {
                Button(p.text("Cancel", "取消")) { dismiss() }; Spacer()
                Button(mode == "new" ? p.text("Add & sign in", "新增並登入") : p.text("Import profile", "匯入目錄")) { add() }
                    .buttonStyle(.borderedProminent).disabled(saving || name.trimmingCharacters(in: .whitespaces).isEmpty || (mode == "existing" && !path.hasPrefix("/")))
            }
        }.padding(24).frame(width: min(450, max(300, layout.size.width - 40)))
        .alert(p.text("Could not add account", "無法新增帳號"), isPresented: Binding(get: { store.error != nil }, set: { if !$0 { store.error = nil } })) { Button(p.text("Keep editing", "繼續編輯")) { store.error = nil } } message: { Text(store.error ?? "") }
    }
    private func add() {
        let previous = Set(store.state?.accounts.map(\.id) ?? [])
        var values: [String: Any] = ["name": name]
        if mode == "default" { values["configDir"] = NSNull() }
        else if mode == "existing" { values["configDir"] = path }
        saving = true
        store.act("add-account", extra: values) { success in
            saving = false
            if success {
                if mode == "new", let added = store.state?.accounts.first(where: { !previous.contains($0.id) }) { store.act("login", account: added.id) }
                dismiss()
            }
        }
    }
}

struct RuleDraft: Equatable {
    var preferred: String, fiveHour: Int, sevenDay: Int, cooldown: Int, hysteresis: Int, poll: Int, freshness: Int
    var returnAfterReset: Bool, models: Bool
    var fallback: String, unknown: String
    var attempts: Int, wakeups: Int
    var returnPolicy: String, accountOrder: [String]
    init(_ s: PanelState) {
        preferred = s.preferredAccount; fiveHour = s.thresholdFiveHour; sevenDay = s.thresholdSevenDay
        cooldown = s.switchCooldownSeconds; hysteresis = s.hysteresisPoints; poll = s.pollSeconds; freshness = s.usageFreshSeconds
        returnAfterReset = s.returnAfterReset; models = s.includeModelLimits; fallback = s.fallbackPolicy; unknown = s.unknownUsagePolicy
        attempts = s.maxFailoverAttempts; wakeups = s.maxConcurrentWakeups
        returnPolicy = s.returnPolicy ?? "preferred"
        accountOrder = s.accounts.sorted { ($0.config.priority, $0.id) < ($1.config.priority, $1.id) }.map(\.id)
    }
    var payload: [String: Any] { ["preferredAccount": preferred, "thresholdFiveHour": fiveHour, "thresholdSevenDay": sevenDay,
        "switchCooldownSeconds": cooldown, "hysteresisPoints": hysteresis, "pollSeconds": poll, "usageFreshSeconds": freshness,
        "returnAfterReset": returnPolicy == "priority" ? true : returnAfterReset, "returnPolicy": returnPolicy, "accountOrder": accountOrder,
        "includeModelLimits": models, "fallbackPolicy": returnPolicy == "priority" ? "priority" : fallback, "unknownUsagePolicy": unknown,
        "maxFailoverAttempts": attempts, "maxConcurrentWakeups": wakeups] }
}

struct RulesView: View {
    @ObservedObject var store: PanelStore
    let state: PanelState
    @ObservedObject private var editor: SettingsDraft<RuleDraft>
    init(store: PanelStore, state: PanelState) {
        self.store = store; self.state = state
        let session = store.rulesDraft ?? SettingsDraft(RuleDraft(state), revision: state.revision)
        store.rulesDraft = session; _editor = ObservedObject(wrappedValue: session)
    }
    var p: Preferences { store.p }
    var body: some View {
        VStack(spacing: 0) {
            Form {
                Section(p.text("Account rank", "帳號順位")) {
                    Toggle(p.text("Return to the highest available rank", "較前順位可用時自動切回"), isOn: Binding(get: { editor.value.returnPolicy == "priority" }, set: { editor.value.returnPolicy = $0 ? "priority" : "preferred"; if $0 { editor.value.returnAfterReset = true; editor.value.fallback = "priority" } }))
                    if editor.value.returnPolicy == "priority" {
                        AccountOrderEditor(accounts: state.accounts.sorted { ($0.config.priority, $0.id) < ($1.config.priority, $1.id) }.map { RankedAccount(id: $0.id, name: $0.config.name, enabled: $0.config.enabled) }, order: $editor.value.accountOrder, chinese: p.isChinese, reducedMotion: p.reducedMotion)
                        Text(p.text("Drag to rank 1, 2, 3… and save. Ranked mode returns to any recovered higher rank after fresh quota confirmation and the return cooldown. Running replies keep their account.", "拖曳排成 1、2、3… 後儲存。順位模式會在新用量確認可用、並經過切回冷卻後，回到較前順位；進行中的回覆維持原帳號。")).font(.caption).foregroundStyle(.secondary)
                    } else {
                        Text(p.text("Uses the preferred account and fallback settings below. Enable ranked return to drag accounts into a fixed order.", "目前使用下方的優先帳號與遞補設定。開啟順位切回後，可拖曳帳號設定固定順序。")).font(.caption).foregroundStyle(.secondary)
                    }
                }
                Section(p.text("Automatic selection", "自動選擇")) {
                    if editor.value.returnPolicy != "priority" {
                    Picker(p.text("Preferred account", "優先帳號"), selection: $editor.value.preferred) {
                        if state.accounts.isEmpty { Text(p.text("Add an account first", "請先新增帳號")).tag("") }
                        ForEach(state.accounts.filter { $0.config.enabled }) { Text($0.config.name).tag($0.id) }
                    }
                    }
                    Stepper(p.text("5-hour threshold: \(editor.value.fiveHour)%", "5 小時門檻：\(editor.value.fiveHour)%"), value: $editor.value.fiveHour, in: 1...100)
                    Stepper(p.text("7-day threshold: \(editor.value.sevenDay)%", "7 天門檻：\(editor.value.sevenDay)%"), value: $editor.value.sevenDay, in: 1...100)
                    if editor.value.returnPolicy != "priority" { Toggle(p.text("Return to preferred after verified reset", "確認重設後回到優先帳號"), isOn: $editor.value.returnAfterReset) }
                    Toggle(p.text("Include available model-specific limits", "納入已取得的個別模型額度"), isOn: $editor.value.models)
                    Text(p.text("Save & apply makes edits effective. Local thresholds do not change provider limits; account overrides still take precedence.", "按「儲存並套用」後才會生效。本機門檻不會改變服務端限制，個別帳號的自訂門檻仍優先。")).font(.caption).foregroundStyle(.secondary)
                    if editor.value.returnPolicy != "priority" { Picker(p.text("Fallback order", "遞補方式"), selection: $editor.value.fallback) {
                        Text(p.text("Priority, then account ID", "遞補順序，再以帳號 ID 排序")).tag("priority")
                        Text(p.text("Most quota headroom", "剩餘額度比例較高者")).tag("most-headroom")
                    } }
                }
                Section(p.text("Stability & missing data", "穩定性與未知用量")) {
                    Stepper(p.text("Return cooldown: \(editor.value.cooldown)s", "切回冷卻：\(editor.value.cooldown) 秒"), value: $editor.value.cooldown, in: 0...3600, step: 5)
                    Stepper(p.text("Re-entry margin: \(editor.value.hysteresis) points", "重新選用緩衝：\(editor.value.hysteresis) 個百分點"), value: $editor.value.hysteresis, in: 0...49)
                    Picker(p.text("When current usage is stale", "目前用量過期時"), selection: $editor.value.unknown) {
                        Text(p.text("Keep current verified login", "保留目前已確認登入")).tag("hold-current")
                        Text(p.text("Pause until usage is fresh", "暫停直到取得新用量")).tag("pause")
                    }
                    Picker(p.text("Check usage every", "用量查詢間隔"), selection: $editor.value.poll) {
                        ForEach([120, 180, 300, 600, 900, 1800], id: \.self) { Text(p.text("\($0 / 60) minutes", "\($0 / 60) 分鐘")).tag($0) }
                    }
                    Stepper(editor.value.freshness == 0 ? p.text("Freshness: automatic", "用量有效時間：自動") : p.text("Freshness: \(editor.value.freshness)s", "用量有效時間：\(editor.value.freshness) 秒"), value: $editor.value.freshness, in: 0...7200, step: 30)
                    Stepper(p.text("Safe failovers per request: \(editor.value.attempts)", "每個請求安全備援次數：\(editor.value.attempts)"), value: $editor.value.attempts, in: 0...4)
                    Stepper(p.text("Concurrent wakeups: \(editor.value.wakeups)", "同時喚醒數：\(editor.value.wakeups)"), value: $editor.value.wakeups, in: 1...4)
                    Text(p.text("Emergency failover bypasses the return cooldown. Manual selection overrides local soft thresholds, but never a provider cooldown or invalid login.", "緊急備援不受切回冷卻限制。手動指定會覆寫本機門檻，但不會略過服務端暫停或無效登入。"))
                        .font(.caption).foregroundStyle(.secondary)
                }
                if !state.warnings.isEmpty { Section(p.text("Configuration notes", "設定提醒")) { ForEach(state.warnings.indices, id: \.self) { Text(state.warnings[$0].message).font(.caption).foregroundStyle(.orange) } } }
            }.formStyle(.grouped).frame(minHeight: 0, maxHeight: .infinity)
            RulesSaveBar(dirty: editor.dirty, saving: editor.saving, saved: editor.saved, failed: editor.failed, online: store.online, chinese: p.isChinese,
                effective: p.text("Saved globals: 5h \(state.thresholdFiveHour)% · 7d \(state.thresholdSevenDay)%", "已生效全域：5 小時 \(state.thresholdFiveHour)% · 7 天 \(state.thresholdSevenDay)%"),
                reload: { let latest = store.state ?? state; editor.reload(RuleDraft(latest), revision: latest.revision) }, save: saveRules)
        }
        .onAppear { let latest = store.state ?? state; editor.synchronize(RuleDraft(latest), revision: latest.revision) }
        .onChange(of: state.revision) { _, _ in editor.synchronize(RuleDraft(state), revision: state.revision) }
    }
    private func saveRules() {
        guard let submission = editor.beginSave() else { return }
        store.save(submission.value.payload, revision: submission.revision) { success in
            editor.complete(success: success, persisted: success ? store.state.map(RuleDraft.init) : nil, revision: success ? store.state?.revision : nil)
        }
    }
}

struct PreferencesView: View {
    @ObservedObject var store: PanelStore
    @State private var draft: Preferences
    @State private var revision: Int
    @State private var saving = false
    @State private var saved = false
    init(store: PanelStore, state: PanelState) { self.store = store; _draft = State(initialValue: state.preferences); _revision = State(initialValue: state.revision) }
    var p: Preferences { store.p }
    var body: some View {
        VStack(spacing: 0) {
            Form {
                Section(p.text("Panel", "面板")) {
                    Picker(p.text("Appearance", "外觀"), selection: $draft.appearance) { Text(p.text("System", "跟隨系統")).tag("system"); Text(p.text("Light", "淺色")).tag("light"); Text(p.text("Dark", "深色")).tag("dark") }
                    Picker(p.text("Accent", "強調色"), selection: $draft.accent) { ForEach(["mint", "blue", "violet", "amber", "rose", "slate"], id: \.self) { Text(p.colorName($0)).tag($0) } }
                    Picker(p.text("Active account highlight", "使用中帳號底色"), selection: $draft.activeHighlight) { Text(p.text("Orange", "橘色")).tag("orange"); Text(p.text("Accent", "強調色")).tag("accent"); Text(p.text("Neutral", "中性")).tag("neutral") }
                    Picker(p.text("Language", "語言"), selection: $draft.language) { Text(p.text("System", "跟隨系統")).tag("system"); Text("English").tag("en"); Text("繁體中文").tag("zh-Hant") }
                    Picker(p.text("Density", "資訊密度"), selection: $draft.density) { Text(p.text("Comfortable", "舒適")).tag("comfortable"); Text(p.text("Compact", "緊湊")).tag("compact") }
                    Picker(p.text("Quota values", "額度數字"), selection: $draft.usageDisplay) { Text(p.text("Used", "已使用")).tag("used"); Text(p.text("Remaining", "剩餘")).tag("remaining") }
                    Stepper(p.text("Width: \(draft.panelWidth) pt", "寬度：\(draft.panelWidth) 點"), value: $draft.panelWidth, in: 360...640, step: 10)
                    Stepper(p.text("Max height: \(draft.panelMaxHeight) pt", "最大高度：\(draft.panelMaxHeight) 點"), value: $draft.panelMaxHeight, in: 480...900, step: 10)
                    Toggle(p.text("Reduce motion", "減少動態效果"), isOn: $draft.reducedMotion)
                }
                Section(p.text("Menu bar", "選單列")) {
                    Picker(p.text("Account label", "帳號標籤"), selection: $draft.statusLabel) { Text(p.text("Short label", "縮寫")).tag("short"); Text(p.text("Name", "名稱")).tag("name"); Text(p.text("None", "隱藏")).tag("none") }
                    Toggle(p.text("Show icon", "顯示圖示"), isOn: $draft.showStatusIcon)
                    ForEach(["five_hour", "seven_day"], id: \.self) { key in
                        Toggle(key == "five_hour" ? p.text("Show 5-hour quota", "顯示 5 小時用量") : p.text("Show 7-day quota", "顯示 7 天用量"), isOn: Binding(get: { draft.statusMetrics.contains(key) }, set: { enabled in draft.statusMetrics.removeAll { $0 == key }; if enabled { draft.statusMetrics.append(key) } }))
                    }
                    Toggle(p.text("Show reset countdown", "顯示重設倒數"), isOn: $draft.showResetCountdown)
                    Toggle(p.text("Open at login", "登入時開啟面板"), isOn: $draft.launchAtLogin)
                }
                Section(p.text("Notifications", "通知")) {
                    ForEach(["switch", "authFailure", "wakeupFailure"], id: \.self) { key in
                        Toggle(key == "switch" ? p.text("Account switches", "帳號切換") : key == "authFailure" ? p.text("Login needs attention", "登入需要處理") : p.text("Wakeup failures", "喚醒失敗"), isOn: Binding(get: { draft.notifications[key] ?? false }, set: { draft.notifications[key] = $0 }))
                    }
                }
                Section(p.text("Claude Code status line", "Claude Code 狀態列")) {
                    Text(p.text("Profile labels are optional for each account. In Accounts, choose … → Edit profile & wakeup → Profile. Your original script stays intact. The label follows the selected route for the next request; an in-flight reply keeps its previous account.", "每個帳號可自行選擇是否顯示 profile 標籤。到「帳號 → … → 編輯帳號與喚醒 → 帳號」開啟，原本的腳本會保留。標籤表示下一個請求選用的帳號；回覆中的請求仍保留原帳號。"))
                        .font(.callout).foregroundStyle(.secondary)
                    if store.state?.statusLineError == true { Label(p.text("Status-line setup needs attention. Existing settings were kept; review the account's status-line option.", "狀態列設定需要處理；已保留既有設定，請檢查帳號的狀態列選項。"), systemImage: "exclamationmark.triangle").foregroundStyle(.orange) }
                }
            }.formStyle(.grouped)
            HStack {
                Button(p.text("Reload", "重新載入")) { if let state = store.state { draft = state.preferences; revision = state.revision; saved = false } }.buttonStyle(.borderless)
                Spacer()
                Button(saved ? p.text("Saved", "已儲存") : p.text("Save preferences", "儲存偏好")) {
                    let loginChanged = draft.launchAtLogin != store.p.launchAtLogin
                    saving = true
                    store.save(["preferences": draft.payload], revision: revision) { success in
                        saving = false; saved = success
                        if success {
                            revision = store.state?.revision ?? revision
                            if loginChanged { store.helper(["login-item", draft.launchAtLogin ? "true" : "false", "--app-bundle", Bundle.main.bundlePath]) }
                        }
                    }
                }.buttonStyle(.borderedProminent).disabled(saving)
            }.padding(.horizontal, 18).padding(.vertical, 12)
        }.onChange(of: draft) { _, _ in saved = false }
    }
}
