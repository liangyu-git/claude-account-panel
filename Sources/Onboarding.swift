import AppKit
import SwiftUI

struct OnboardingView: View {
    @ObservedObject var store: PanelStore
    @EnvironmentObject var layout: PanelLayout
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.colorScheme) private var colorScheme
    let startAt: Int
    let finish: (String) -> Void
    @State private var step = 0
    @State private var initialized = false
    @State private var draftRevision = 0
    @State private var selected = ""
    @State private var name = ""
    @State private var preferred = ""
    @State private var threshold = 90
    @State private var weeklyThreshold = 90
    @State private var thresholdsExpanded = false
    @State private var sharing = Set<String>()
    @State private var labels = Set<String>()
    @State private var routing = false
    @State private var scheduling = false
    @State private var launchAtLogin = false
    @State private var saving = false
    @State private var adding = false
    @State private var editing: Account?
    @State private var appeared = false
    @State private var movingForward = true
    var p: Preferences { store.p }
    var actionTint: Color { colorScheme == .light && p.accent == "mint" ? Color(red: 0, green: 0.45, blue: 0.40) : p.tint }
    var motionDisabled: Bool { p.reducedMotion || reduceMotion }
    var candidates: [DiscoveredProfile] { store.state?.discoveredProfiles ?? [] }
    var accounts: [Account] { store.state?.accounts ?? [] }
    var titles: [String] { [p.text("Your first account", "匯入第一個帳號"), p.text("How accounts switch", "帳號如何切換"), p.text("Wake up on your schedule", "安排定時喚醒"), p.text("Your terminal, your choice", "終端機顯示，由你決定"), accounts.isEmpty ? p.text("Tour complete", "教學已完成") : p.text("Your setup at a glance", "確認你的設定")] }
    var firstImport: DiscoveredProfile? { step == 0 && accounts.isEmpty ? candidates.first { $0.id == selected && !$0.imported } : nil }
    var body: some View {
        VStack(spacing: 0) {
            stepRail
            ScrollViewReader { scroll in
              ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    if layout.size.height >= 560 {
                        OnboardingIllustration(step: step, tint: actionTint, reducedMotion: motionDisabled,
                            profile: store.state?.active?.config.name ?? accounts.first?.config.name ?? p.text("Your account", "你的帳號"), p: p).id(step)
                    }
                    Text(titles[step]).font(.system(size: 24, weight: .bold, design: .rounded)).fixedSize(horizontal: false, vertical: true)
                    if !store.online { offline }
                    else { page }
                    if store.online && step > 0 && step < 4 {
                        Button(p.text("Reload saved choices", "重新載入已儲存選項")) { store.request(completion: { success in if success { loadChoices() } }) }
                            .buttonStyle(.borderless).font(.callout).disabled(saving)
                    }
                }.padding(22).frame(maxWidth: .infinity, alignment: .leading).id("guide-content")
                    .opacity(appeared ? 1 : 0)
                    .offset(x: appeared || motionDisabled ? 0 : movingForward ? 12 : -12)
              }
              .onChange(of: step) { _, _ in scroll.scrollTo("guide-content", anchor: .top) }
            }
            Divider()
            HStack(spacing: 10) {
                if step > 0 { Button(p.text("Back", "上一步")) { move(to: step - 1) }.disabled(saving) }
                Button(p.text("Finish later", "稍後再設定")) { complete("accounts") }.buttonStyle(.borderless).disabled(saving || !store.online)
                Spacer(minLength: 4)
                if saving { ProgressView().controlSize(.small).accessibilityLabel(p.text("Saving your choice", "正在儲存選項")) }
                if let candidate = firstImport {
                    Button(saving ? p.text("Importing…", "匯入中…") : p.text("Import & continue", "同意匯入並繼續")) { importProfile(candidate, advance: true) }
                        .buttonStyle(.borderedProminent).disabled(saving || !store.online || name.trimmingCharacters(in: .whitespaces).isEmpty)
                } else if step < 4 {
                    Button(saving ? p.text("Saving…", "儲存中…") : step == 1 && !accounts.isEmpty ? p.text("Save routing choices", "儲存轉送選擇") : p.text("Continue", "繼續")) { next() }
                        .buttonStyle(.borderedProminent).disabled(saving || !store.online || (step == 1 && (routing && sharing.isEmpty || min(threshold, weeklyThreshold) <= (store.state?.hysteresisPoints ?? 5))))
                } else {
                    Button(saving ? p.text("Saving…", "儲存中…") : p.text("Open accounts", "開啟帳號面板")) { complete("accounts") }
                        .buttonStyle(.borderedProminent).disabled(saving || !store.online)
                }
            }.padding(18)
        }
        .tint(actionTint)
        .onAppear { initialize() }
        .task(id: step) {
            if motionDisabled { appeared = true; return }
            appeared = false
            await Task.yield()
            guard !Task.isCancelled else { return }
            withAnimation(.easeOut(duration: 0.24)) { appeared = true }
        }
        .onChange(of: store.online) { _, _ in initialize() }
        .onReceive(NotificationCenter.default.publisher(for: .capDemoContinueGuide)) { _ in if store.demo { next() } }
        .onChange(of: selected) { _, value in if let profile = candidates.first(where: { $0.id == value }) { name = profile.name } }
        .sheet(isPresented: $adding, onDismiss: { loadChoices() }) { AddAccountView(store: store).environmentObject(layout) }
        .sheet(item: $editing, onDismiss: { draftRevision = store.state?.revision ?? draftRevision }) { AccountEditor(store: store, account: $0, initialPage: "wakeup").environmentObject(layout) }
        .alert(p.text("Your changes need attention", "請檢查這項設定"), isPresented: Binding(get: { store.error != nil && !adding && editing == nil }, set: { if !$0 { store.error = nil } })) {
            Button(p.text("Keep editing", "繼續設定")) { store.error = nil }
        } message: { Text(store.error ?? "") }
    }
    private var stepRail: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(p.text("MAKE IT YOURS", "設定你的使用方式")).font(.system(size: 10, weight: .bold)).tracking(1).foregroundStyle(actionTint)
                Spacer()
                Text(p.text("Step \(step + 1) of 5", "第 \(step + 1) 步，共 5 步")).font(.system(size: 11)).monospacedDigit().foregroundStyle(.secondary)
            }
            HStack(spacing: 6) {
                ForEach(0..<5) { index in
                    HStack(spacing: 6) {
                        ZStack {
                            Circle().fill(index <= step ? actionTint : Color.primary.opacity(0.08))
                            if index < step { Image(systemName: "checkmark").font(.system(size: 10, weight: .bold)) }
                            else { Text("\(index + 1)").font(.system(size: 10, weight: .semibold)).monospacedDigit() }
                        }.foregroundStyle(index <= step ? Color(nsColor: .windowBackgroundColor) : Color.secondary).frame(width: 22, height: 22)
                        if index < 4 { Capsule().fill(index < step ? actionTint.opacity(0.65) : Color.primary.opacity(0.08)).frame(height: 2) }
                    }
                }
            }.animation(motionDisabled ? nil : .easeInOut(duration: 0.24), value: step).accessibilityHidden(true)
        }.padding(.horizontal, 22).padding(.top, 10).padding(.bottom, 2)
    }
    private var offline: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text(p.text("Let's connect the local helper first. Install official Claude Code and let the app start its local service; no account is imported yet.", "先連接本機輔助服務。請安裝官方 Claude Code，再啟動本機服務；目前還沒有匯入任何帳號。"))
            Link(p.text("Install official Claude Code ↗", "安裝官方 Claude Code ↗"), destination: URL(string: "https://code.claude.com/docs/en/setup")!)
            Button(p.text("Start or retry connection", "啟動或重新連線")) { store.error = nil; store.start() }.buttonStyle(.borderedProminent)
            Text(p.text("Homebrew supplies Python automatically. If you built from source, install python@3.13 first. Your existing Claude setup stays in place.", "Homebrew 會自動安裝 Python；從原始碼建置則需先安裝 python@3.13。原本的 Claude 設定會保留。"))
                .font(.callout).foregroundStyle(Color.primary.opacity(0.72))
        }
    }
    @ViewBuilder private var page: some View {
        if step == 0 {
            Text(p.text("Already use Claude Code here? Import that profile with your permission. Your login and conversations stay where they are; the official CLI verifies the login after import.", "這台電腦已在用 Claude Code？你可以同意匯入現有設定目錄。登入與對話保留原位，匯入後由官方 CLI 確認登入。"))
            if !candidates.filter({ !$0.imported }).isEmpty {
                Picker(p.text("Existing profile", "現有設定目錄"), selection: $selected) {
                    Text(p.text("Choose a profile", "選擇設定目錄")).tag("")
                    ForEach(candidates.filter { !$0.imported }) { Text($0.name).tag($0.id) }
                }
                if let candidate = candidates.first(where: { $0.id == selected }) {
                    Text(candidate.configDir ?? "~/.claude").font(.callout.monospaced()).foregroundStyle(Color.primary.opacity(0.72)).textSelection(.enabled)
                    if let email = candidate.email { Text(email).font(.callout).foregroundStyle(Color.primary.opacity(0.72)) }
                    VStack(alignment: .leading, spacing: 6) {
                        Text(p.text("Account display name", "帳號顯示名稱（可修改）")).font(.callout)
                        TextField(p.text("Account name", "帳號名稱"), text: $name).textFieldStyle(.roundedBorder)
                    }
                    if !accounts.isEmpty {
                        Button(saving ? p.text("Importing…", "匯入中…") : p.text("Import another profile", "匯入這個帳號")) { importProfile(candidate) }
                            .disabled(saving || name.trimmingCharacters(in: .whitespaces).isEmpty)
                    }
                }
            } else {
                note(accounts.isEmpty ? p.text("No existing profile was found. Choose Add or import below, or continue and set it up later.", "尚未找到既有設定目錄。可在下方新增或匯入，也可以先繼續教學、稍後再設定。") : p.text("Your imported accounts are listed below. You can add more at any time.", "已匯入的帳號列在下方，之後隨時都能新增。"), icon: "info.circle")
            }
            ForEach(accounts) { account in Label(account.config.name, systemImage: "checkmark.circle.fill").foregroundStyle(p.tint) }
            Button(p.text("Add or import another account…", "新增或匯入其他帳號…")) { adding = true }
            Button(p.text("Look for profiles again", "重新尋找設定目錄")) { store.act("discover-profiles") }.buttonStyle(.borderless)
            if accounts.isEmpty { Button(p.text("Explore without importing", "先不匯入，繼續教學")) { move(to: 1) }.buttonStyle(.borderless).disabled(saving) }
            note(p.text("Continue without importing to explore first. Shared routing, wakeups and terminal changes require their own choices.", "也可以先不匯入，繼續了解功能。共用轉送、定時喚醒與終端機顯示會分別讓你選擇。"), icon: "hand.raised")
        } else if step == 1 {
            Text(p.text("Choose which profiles share account selection. Set your preferred account and thresholds below; advanced choices live in Rules.", "選擇哪些目錄共用帳號選擇。下方可設定優先帳號與門檻，進階選項在「規則」。"))
            if accounts.isEmpty { note(p.text("Add an account first to enable routing. You can still finish the tour.", "先新增帳號才能啟用轉送，現在仍可完成教學。"), icon: "person.crop.circle.badge.plus") }
            else {
                if accounts.count < 2 { Button(p.text("Add a second account…", "新增第二個帳號…")) { adding = true }.buttonStyle(.borderless) }
                VStack(alignment: .leading, spacing: 10) {
                    Toggle(p.text("Enable shared account routing", "啟用共用帳號轉送"), isOn: $routing)
                    Text(routing ? p.text("Applies to: ", "作用範圍：") + (sharing.isEmpty ? p.text("choose below", "請在下方勾選") : accounts.filter { sharing.contains($0.id) }.map { $0.config.name }.joined(separator: ", ")) : p.text("Off: all profiles keep their existing connection.", "已關閉：所有目錄均維持原連線。")).font(.callout)
                    if routing {
                    ForEach(accounts.filter { $0.config.enabled }) { account in
                        Toggle(account.config.name, isOn: membership(account.id, in: $sharing))
                    }
                    if sharing.isEmpty { Text(p.text("Choose at least one profile, or turn routing off to continue monitoring.", "請勾選至少一個目錄；也可以關閉轉送，先繼續監控。")).font(.callout).foregroundStyle(.orange) }
                    Text(p.text("Conversations use the selected account and its organization.", "對話會使用選取的帳號及其所屬組織。")).font(.system(size: 11)).foregroundStyle(Color.secondary)
                    }
                }.padding(12).frame(maxWidth: .infinity, alignment: .leading).background(Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 10))
                Picker(p.text("Preferred account", "優先帳號"), selection: $preferred) { ForEach(accounts.filter { $0.config.enabled }) { Text($0.config.name).tag($0.id) } }
                DisclosureGroup(isExpanded: $thresholdsExpanded) {
                    Stepper(p.text("5-hour switch threshold: \(threshold)%", "5 小時切換門檻：\(threshold)%"), value: $threshold, in: 1...100)
                    Stepper(p.text("7-day switch threshold: \(weeklyThreshold)%", "7 天切換門檻：\(weeklyThreshold)%"), value: $weeklyThreshold, in: 1...100)
                } label: { Text(p.text("Thresholds: 5h \(threshold)% · 7d \(weeklyThreshold)%", "切換門檻：5 小時 \(threshold)% · 7 天 \(weeklyThreshold)%")) }
                if min(threshold, weeklyThreshold) <= (store.state?.hysteresisPoints ?? 5) { Text(p.text("Thresholds must exceed the re-entry margin. Advanced settings are in Rules.", "門檻需高於重新選用緩衝值；進階選項可到「規則」修改。")).font(.callout).foregroundStyle(.orange) }
                note(p.text("Shared routing sends these conversations through the selected account and its organization. Existing gateways are kept; a conflict can be resolved later while you stay in monitoring mode.", "共用轉送會讓這些對話使用選取的帳號及其所屬組織。原本的 gateway 會保留；如有衝突，可先維持監控、稍後再處理。"), icon: "arrow.triangle.branch")
                if accounts.count < 2 { note(p.text("One account can be monitored. Add a second in Accounts to make automatic fallback possible.", "一個帳號可以監控用量；到「帳號」新增第二個帳號後，才能自動遞補。"), icon: "person.2") }
            }
        } else if step == 2 {
            Text(p.text("Open Wakeups → Edit schedule to set each account's times, weekdays, timezone and message. A wakeup sends a small request through official Claude Code and uses quota.", "到「喚醒 → 編輯排程」，可分別設定每個帳號的時間、星期、時區與訊息。喚醒會透過官方 Claude Code 發送小型請求，並消耗額度。"))
            Toggle(p.text("Allow scheduled wakeups", "允許執行定時喚醒"), isOn: $scheduling).disabled(accounts.isEmpty)
            ForEach(accounts) { account in
                HStack {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(account.config.name).fontWeight(.medium)
                        Text(account.config.wakeup.enabled ? account.config.wakeup.times.joined(separator: " · ") : p.text("Schedule off", "此帳號排程關閉")).font(.callout).foregroundStyle(Color.primary.opacity(0.72))
                    }
                    Spacer()
                    Button(p.text("Set times…", "設定時間…")) { editing = account }
                }
            }
            note(p.text("Both this master switch and the account's own schedule must be enabled. Saving does not send a manual wakeup; enabled schedules run at their set times. Sleeping Macs skip missed times.", "總開關與個別帳號排程都開啟後才會執行。儲存不會發送手動喚醒；已啟用的排程會在設定時間執行。電腦睡眠時會略過錯過的時間。"), icon: "clock")
        } else if step == 3 {
            Text(p.text("Would you like Claude Code to show profile:<account name>? This is optional for each imported profile.", "要讓 Claude Code 顯示 profile:<帳號名稱> 嗎？每個已匯入的目錄都可自行選擇。"))
            ForEach(accounts) { account in
                VStack(alignment: .leading, spacing: 7) {
                    Toggle(account.config.name, isOn: membership(account.id, in: $labels))
                    Text(hasStatusLine(account) ? p.text("Existing status line: keep its script and content; replace this app's address or add a profile label.", "已有狀態列：保留腳本與內容，只替換本工具的連線位址，或加上 profile 標籤。") : p.text("No status line found: add just the profile label? Leave off to keep your terminal as it is.", "尚未設定狀態列：要新增 profile 標籤嗎？不勾選就保留原樣。"))
                        .font(.callout).foregroundStyle(Color.primary.opacity(0.72))
                }.padding(12).frame(maxWidth: .infinity, alignment: .leading).background(Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 10))
            }
            if accounts.isEmpty { note(p.text("Import an account before choosing a terminal integration. You can do this later.", "匯入帳號後再選擇終端機整合，之後也能設定。"), icon: "terminal") }
            if store.state?.routingEnabled != true { note(p.text("You're monitoring only. Profile labels will appear after you enable this app's shared routing; existing status lines keep their current output until then.", "目前是監控模式。啟用本工具的共用轉送後才會顯示 profile 標籤；在此之前，原有狀態列維持原本輸出。"), icon: "info.circle") }
            VStack(alignment: .leading, spacing: 8) {
                Text(labels.isEmpty ? p.text("Format preview · no profiles opted in", "格式預覽・目前未選擇任何目錄") : p.text("Preview for: ", "預覽・套用至：") + accounts.filter { labels.contains($0.id) }.map { $0.config.name }.joined(separator: ", ")).font(.callout)
                Text("profile:" + (store.state?.active?.config.name ?? accounts.first(where: { $0.id == preferred })?.config.name ?? "personal")).font(.system(size: 13, design: .monospaced))
                if labels.isEmpty { Text(p.text("Continue will keep status lines unchanged.", "繼續後，原有狀態列維持不變。")).font(.callout).foregroundStyle(Color.primary.opacity(0.72)) }
            }.padding(12).frame(maxWidth: .infinity, alignment: .leading)
                .background(labels.isEmpty ? Color.primary.opacity(0.035) : p.tint.opacity(0.09), in: RoundedRectangle(cornerRadius: 10))
            note(p.text("Labels appear only for this app's active routes and follow the next request's selection. Blank or intentionally hidden status lines stay hidden. Turn off in Accounts → … → Edit profile to restore the original setting.", "只標示本工具啟用中的連線，並跟隨下一個請求的選取帳號。原本刻意隱藏的狀態列仍會隱藏。到「帳號 → … → 編輯帳號」關閉即可還原。"), icon: "arrow.uturn.backward")
        } else {
            Text(p.text("Your settings are saved. The orange account is selected; Monitoring means existing connections are still in place.", "設定已儲存。橘色卡片代表選取的帳號；顯示「監控模式」時，仍維持原本的連線。"))
            if let state = store.state {
                Label(p.text("Selected account: ", "選取的帳號：") + (state.active?.config.name ?? p.text("None yet", "尚未選取")), systemImage: "person.crop.circle.fill")
                    .fontWeight(.semibold).foregroundStyle(colorScheme == .light ? Color(red: 0.60, green: 0.31, blue: 0.03) : Color.orange)
                Label(state.routingEnabled ? p.text("Shared routing on", "共用轉送已開啟") : p.text("Monitoring; existing routes retained", "監控模式，保留原連線"), systemImage: state.routingEnabled ? "arrow.triangle.swap" : "chart.bar")
                if state.routingEnabled {
                    Text(p.text("Profiles: ", "作用目錄：") + accounts.filter { $0.config.enabled && $0.config.routeSessions }.map { $0.config.name }.joined(separator: ", ")).font(.callout)
                    Button(p.text("Review routing choices", "返回檢查轉送範圍")) { move(to: 1) }.buttonStyle(.borderless)
                }
                Label(state.schedulingEnabled ? p.text("Wakeup master switch on", "喚醒總開關已開啟") : p.text("Scheduled wakeups off", "定時喚醒已關閉"), systemImage: "clock")
                Label(accounts.contains { $0.config.statusLineEnabled == true } ? p.text("Status-line profiles: ", "狀態列作用目錄：") + accounts.filter { $0.config.statusLineEnabled == true }.map { $0.config.name }.joined(separator: ", ") : p.text("Status lines unchanged", "狀態列維持原樣"), systemImage: "terminal")
                if state.routingEnabled && state.routingBlocked {
                    note(p.text("Routing is waiting for a verified login or fresh quota. Open Accounts to sync, sign in or review the account before sending requests.", "轉送正等待確認登入或更新額度。請到「帳號」同步、登入或確認身分後再發送請求。"), icon: "exclamationmark.triangle")
                }
            }
            Toggle(p.text("Open panel at login", "登入電腦時開啟面板"), isOn: $launchAtLogin)
            HStack {
                Button(p.text("Open Rules", "前往規則")) { complete("rules") }
                Button(p.text("Open Wakeups", "前往喚醒")) { complete("wakeups") }
            }.disabled(saving)
            Text(p.text("Reopen this tour from the top-right … menu. Usage lookup throttling keeps cached readings; it does not mean your model quota is exhausted.", "可從右上角「…」選單重看教學。用量查詢限流時會保留上次讀值，不代表模型額度已用完。"))
                .font(.callout).foregroundStyle(Color.primary.opacity(0.72))
        }
    }
    private func note(_ text: String, icon: String) -> some View {
        Label { Text(text).fixedSize(horizontal: false, vertical: true) } icon: { Image(systemName: icon).foregroundStyle(p.tint) }
            .font(.system(size: 12)).foregroundStyle(Color.primary.opacity(0.72))
    }
    private func membership(_ id: String, in values: Binding<Set<String>>) -> Binding<Bool> {
        Binding(get: { values.wrappedValue.contains(id) }, set: { enabled in if enabled { values.wrappedValue.insert(id) } else { values.wrappedValue.remove(id) } })
    }
    private func hasStatusLine(_ account: Account) -> Bool {
        candidates.first { $0.configDir == account.config.configDir }?.hasStatusLine ?? (account.config.statusLineEnabled ?? false)
    }
    private func initialize() {
        guard !initialized, let state = store.state else { return }
        initialized = true; step = min(4, max(0, startAt))
        loadChoices(state)
        if let profile = candidates.first(where: { !$0.imported }) { selected = profile.id; name = profile.name }
    }
    private func loadChoices(_ current: PanelState? = nil) {
        guard let state = current ?? store.state else { return }
        draftRevision = state.revision
        preferred = state.preferredAccount; threshold = state.thresholdFiveHour; weeklyThreshold = state.thresholdSevenDay
        routing = state.routingEnabled; scheduling = state.schedulingEnabled; launchAtLogin = state.preferences.launchAtLogin
        sharing = Set(accounts.filter { $0.config.routeSessions }.map(\.id))
        labels = Set(accounts.filter { $0.config.statusLineEnabled == true }.map(\.id))
    }
    private func move(to next: Int, settings: [String: Any] = [:]) {
        guard !saving, (0...4).contains(next), let state = store.state else { return }
        saving = true
        var value = settings; value["onboardingStep"] = next
        store.save(value, revision: settings.isEmpty ? state.revision : draftRevision) { success in
            saving = false
            if success {
                movingForward = next > step
                step = next
                loadChoices()
            }
        }
    }
    private func next() {
        guard !saving, step < 4 else { return }
        if step == 1, !accounts.isEmpty {
            var values: [String: Any] = ["thresholdFiveHour": threshold, "thresholdSevenDay": weeklyThreshold, "routingEnabled": routing]
            if !preferred.isEmpty { values["preferredAccount"] = preferred }
            values["accounts"] = accounts.map { a -> [String: Any] in var v = a.config.payload; v["routeSessions"] = sharing.contains(a.id); return v }
            move(to: 2, settings: values)
        } else if step == 2 { move(to: 3, settings: ["schedulingEnabled": scheduling]) }
        else if step == 3 {
            move(to: 4, settings: ["accounts": accounts.map { a -> [String: Any] in var v = a.config.payload; v["statusLineEnabled"] = labels.contains(a.id); return v }])
        } else { move(to: step + 1) }
    }
    private func importProfile(_ profile: DiscoveredProfile, advance: Bool = false) {
        guard !saving else { return }
        saving = true
        store.act("add-account", extra: ["name": name, "configDir": profile.configDir.map { $0 as Any } ?? NSNull()]) { success in
            saving = false
            if success { selected = ""; name = ""; loadChoices(); if advance { move(to: 1) } }
        }
    }
    private func complete(_ target: String) {
        guard !saving, let state = store.state else { return }
        saving = true
        var prefs = state.preferences
        if step == 4 { prefs.launchAtLogin = launchAtLogin }
        store.save(["onboardingCompleted": true, "preferences": prefs.payload], revision: step == 4 ? draftRevision : state.revision) { success in
            saving = false
            if success {
                if prefs.launchAtLogin != state.preferences.launchAtLogin { store.helper(["login-item", prefs.launchAtLogin ? "true" : "false", "--app-bundle", Bundle.main.bundlePath]) }
                finish(target)
            }
        }
    }
}

/// A compact, finite illustration of the choice on this page, not a loading gate.
private struct OnboardingIllustration: View {
    let step: Int
    let tint: Color
    let reducedMotion: Bool
    let profile: String
    let p: Preferences
    @State private var entered = false
    private var source: String { ["terminal", "person.crop.circle", "clock", "terminal", "checkmark"][step] }
    private var destination: String { ["person.crop.circle.badge.checkmark", "arrow.triangle.swap", "sun.max", "text.alignleft", "person.2.fill"][step] }
    private var caption: String {
        [p.text("Your login stays in place", "登入與對話，保留原位"), p.text("One choice. Your next request.", "一次選取，套用至下一個請求"),
         p.text("A schedule for every account", "每個帳號，都有自己的時間"), p.text("A clear name in your terminal", "在終端機，看清使用中的帳號"), p.text("You're in control", "所有選項，由你掌握")][step]
    }
    var body: some View {
        HStack(spacing: 14) {
            ZStack {
                RoundedRectangle(cornerRadius: 13).fill(tint.opacity(0.10))
                Image(systemName: source).font(.system(size: 25, weight: .medium))
            }.frame(width: step == 0 || step == 4 ? 56 : 36, height: step == 0 || step == 4 ? 56 : 36).scaleEffect(entered || reducedMotion ? 1 : 0.94)
            Image(systemName: "arrow.right").font(.system(size: 13, weight: .semibold)).foregroundStyle(tint.opacity(0.55))
                .offset(x: entered || reducedMotion ? 0 : -6)
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 7) {
                    Image(systemName: destination).font(.system(size: 16, weight: .semibold))
                    Text(step == 3 ? "profile:" + profile : step == 4 ? p.text("Ready when you are", "準備就緒") : p.text("Claude Accounts", "Claude Accounts"))
                        .font(.system(size: 12, weight: .semibold, design: step == 3 ? .monospaced : .default)).lineLimit(1).truncationMode(.middle)
                }
                Text(caption).font(.system(size: 11)).foregroundStyle(Color.secondary).fixedSize(horizontal: false, vertical: true)
            }.offset(x: entered || reducedMotion ? 0 : -8).opacity(entered || reducedMotion ? 1 : 0)
                .animation(reducedMotion ? nil : .spring(response: 0.32, dampingFraction: 0.88).delay(0.06), value: entered)
            Spacer(minLength: 0)
        }.foregroundStyle(tint).padding(14).frame(maxWidth: .infinity, alignment: .leading)
            .background(tint.opacity(0.035), in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(tint.opacity(0.12)))
            .animation(reducedMotion ? nil : .spring(response: 0.32, dampingFraction: 0.88), value: entered)
            .onAppear { entered = true }
            .accessibilityElement(children: .ignore).accessibilityLabel(caption)
    }
}
