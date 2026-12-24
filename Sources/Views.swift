import AppKit
import SwiftUI

struct QuotaView: View {
    let title: String, window: UsageWindow?
    let threshold: Int, freshness: Int
    let p: Preferences
    var stale: Bool { guard let w = window else { return true }; return Date().timeIntervalSince1970 - w.observedAt > Double(freshness) || (w.resetsAt.map { $0 <= Date().timeIntervalSince1970 } ?? false) }
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(title).foregroundStyle(Color.primary.opacity(0.76))
                Spacer(minLength: 2)
                Text(window.map { "\(Int((p.usageDisplay == "remaining" ? 100 - $0.usedPercentage : $0.usedPercentage).rounded()))%" } ?? "—")
                    .fontWeight(.semibold).monospacedDigit()
            }.font(.system(size: 12))
            ProgressView(value: min(100, max(0, window.map { p.usageDisplay == "remaining" ? 100 - $0.usedPercentage : $0.usedPercentage } ?? 0)), total: 100)
                .tint(stale ? .gray : (window?.usedPercentage ?? 0) >= Double(threshold) ? .orange : p.tint)
            if let w = window {
                if stale { Text(p.text("Awaiting fresh usage", "等待更新用量")).foregroundStyle(Color.primary.opacity(0.76)) }
                else if let reset = w.resetsAt { Text(p.text("Resets ", "重設 ") + dateLabel(reset, p)).foregroundStyle(Color.primary.opacity(0.76)) }
                else { Text(p.text("Window not started", "此時段尚未啟動")).foregroundStyle(Color.primary.opacity(0.76)) }
            } else { Text(p.text("Usage unavailable", "尚無用量資料")).foregroundStyle(Color.primary.opacity(0.76)) }
        }.font(.system(size: 12)).foregroundStyle(Color.primary.opacity(0.76))
    }
}

struct AccountCard: View {
    @Environment(\.colorScheme) private var colorScheme
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @ObservedObject var store: PanelStore
    let account: Account, state: PanelState
    let edit: () -> Void
    @State private var reviewingIdentity = false
    var p: Preferences { state.preferences }
    var selected: Bool { state.activeAccount == account.id }
    var highlight: Color { p.activeHighlight == "orange" ? .orange : p.activeHighlight == "accent" ? p.tint : .gray }
    var health: String {
        if !account.config.enabled { return "disabled" }
        if account.authStatus != "ready" { return account.authStatus }
        if let query = account.queryStatus, query != "current" { return query }
        return account.routeStatus
    }
    var body: some View {
        VStack(alignment: .leading, spacing: p.density == "compact" ? 9 : 13) {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: selected ? "person.crop.circle.fill.badge.checkmark" : "person.crop.circle")
                    .font(.system(size: 25)).foregroundStyle(selected ? highlight : Color.named(account.config.color))
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 7) {
                        Text(account.config.name).font(.system(size: 14, weight: .semibold)).lineLimit(1)
                        if selected {
                            Text(store.online && state.routingEnabled && !state.routingBlocked ? p.text("IN USE", "使用中") : p.text("SELECTED", "已選取"))
                                .font(.system(size: 9, weight: .heavy)).foregroundStyle(.black)
                                .padding(.horizontal, 7).padding(.vertical, 4).background(highlight, in: Capsule())
                        }
                    }
                    Text(account.email ?? p.text("Subscription profile", "訂閱帳號設定目錄")).font(.system(size: 12)).foregroundStyle(Color.primary.opacity(0.76)).lineLimit(1)
                }
                Spacer(minLength: 0)
                Menu {
                    Button(p.text("Edit profile & wakeup…", "編輯帳號與喚醒…"), action: edit)
                    Button(p.text("Sync login", "同步登入")) { store.act("authorize", account: account.id) }
                    Button(p.text("Sign in…", "登入…")) { store.act("login", account: account.id) }
                    if account.authStatus == "identity-changed" {
                        Button(p.text("Review changed identity…", "確認已變更的身分…")) { reviewingIdentity = true }
                    }
                    Divider()
                    Button(p.text("Remove management; keep history", "移除管理並保留對話")) { store.act("remove-account", account: account.id) }
                } label: { Image(systemName: "ellipsis") }.menuStyle(.borderlessButton).fixedSize()
            }
            if health != "ready" {
                HStack(alignment: .top, spacing: 5) {
                    Image(systemName: health == "query-cooldown" ? "clock" : "exclamationmark.circle")
                    Text(statusLabel(health, p) + (health == "query-cooldown" ? p.text(" · cached quota retained", " · 保留上次用量") : ""))
                }.font(.system(size: 12)).foregroundStyle(colorScheme == .dark ? Color.orange : Color(red: 0.60, green: 0.31, blue: 0.03)).fixedSize(horizontal: false, vertical: true)
                if let next = account.nextFetchAt, health == "query-cooldown" {
                    Text(p.text("Next lookup ", "下次查詢 ") + dateLabel(next, p)).font(.system(size: 12)).foregroundStyle(Color.primary.opacity(0.76))
                    Text(p.text("Usage lookup only; model requests have separate limits.", "只影響用量查詢，不代表模型額度耗盡。")).font(.system(size: 11)).foregroundStyle(Color.secondary)
                }
                if let detail = account.authError, account.authStatus != "ready" { Text(detail).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
            }
            if !account.config.routeSessions {
                Button(p.text("Sessions keep their route · set up sharing…", "此目錄維持原連線 · 設定共用轉送…"), action: edit)
                    .buttonStyle(.borderless).font(.system(size: 11))
            }
            HStack(alignment: .top, spacing: 20) {
                QuotaView(title: p.text("5 hours", "5 小時"), window: account.usage["five_hour"], threshold: account.config.thresholdFiveHour ?? state.thresholdFiveHour, freshness: state.usageFreshSeconds == 0 ? max(180, state.pollSeconds * 3) : state.usageFreshSeconds, p: p)
                QuotaView(title: p.text("7 days", "7 天"), window: account.usage["seven_day"], threshold: account.config.thresholdSevenDay ?? state.thresholdSevenDay, freshness: state.usageFreshSeconds == 0 ? max(180, state.pollSeconds * 3) : state.usageFreshSeconds, p: p)
            }
            if !account.sharedQuotaWith.isEmpty {
                Label(p.text("Shares quota with another imported login", "與另一個已匯入登入共用額度"), systemImage: "link").font(.system(size: 11)).foregroundStyle(.secondary)
            }
            HStack(spacing: 8) {
                if let last = account.lastUsageAt {
                    Text(ageLabel(last, p)).monospacedDigit()
                } else { Text(p.text("Not observed yet", "尚未取得用量")) }
                Spacer(minLength: 0)
                if account.authStatus == "ready" {
                    Button(account.wakeupRunning ? p.text("Waking…", "喚醒中…") : p.text("Wake", "喚醒")) { store.act("wakeup", account: account.id) }
                        .disabled(account.wakeupRunning || !account.config.enabled || !store.online)
                    Button(selected && state.mode == "manual" ? p.text("Pinned", "已指定") : p.text("Use", "使用")) { store.act("use", account: account.id) }
                        .disabled(!account.config.enabled || !store.online || (selected && state.mode == "manual"))
                        .help(p.text("Manual selection overrides your local threshold; provider limits still apply.", "手動指定會略過本機切換門檻，服務端限制仍然有效。"))
                } else {
                    Button(account.loginRunning ? p.text("Signing in…", "登入中…") : p.text("Sign in", "登入")) { store.act("login", account: account.id) }
                        .disabled(account.loginRunning || !account.config.enabled)
                }
            }.font(.system(size: 11)).foregroundStyle(Color.primary.opacity(0.76)).controlSize(.small)
        }
        .padding(p.density == "compact" ? 12 : 15)
        .background(selected ? highlight.opacity(colorScheme == .dark ? 0.28 : 0.22) : Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 13))
        .overlay(RoundedRectangle(cornerRadius: 13).stroke(selected ? highlight.opacity(0.95) : Color.primary.opacity(0.09), lineWidth: selected ? 2 : 1))
        .animation(p.reducedMotion || reduceMotion ? nil : .easeInOut(duration: 0.12), value: selected)
        .alert(p.text("Use this changed login?", "使用變更後的登入？"), isPresented: $reviewingIdentity) {
            Button(p.text("Cancel", "取消"), role: .cancel) {}
            Button(p.text("Accept identity", "確認使用此身分")) { store.act("accept-identity", account: account.id, extra: ["expectedPrincipal": account.pendingPrincipal ?? ""]) }
        } message: { Text((account.pendingEmail ?? p.text("Email unavailable", "尚無電子郵件")) + "\n" + (account.pendingOrganization ?? "") + "\n\n" + p.text("Future requests for this profile may use this account and organization.", "此設定目錄後續請求可能使用這個帳號與組織。")) }
    }
}

struct PanelView: View {
    private struct AccountEdit: Identifiable {
        let account: Account
        let page: String
        var id: String { account.id }
    }

    @ObservedObject var store: PanelStore
    @EnvironmentObject var layout: PanelLayout
    var onClose: () -> Void
    @State var tab = "accounts"
    @State private var editing: AccountEdit?
    @State private var adding = false
    @State private var manualGuide = false
    @State private var guideStart = 0
    var p: Preferences { store.p }
    var guiding: Bool { manualGuide || (store.demo && tab == "guide") || (!store.demo && (store.state?.onboardingCompleted == false || (store.state == nil && store.firstLaunch))) }
    var body: some View {
        VStack(spacing: 0) {
            header
            if guiding {
                OnboardingView(store: store, startAt: store.demo ? Int(demoArgument("--step") ?? "0") ?? 0 : manualGuide ? guideStart : store.state?.onboardingStep ?? 0) { target in manualGuide = false; tab = target }
            } else if let state = store.state {
                routeSummary(state)
                Picker(p.text("Section", "分頁"), selection: $tab) {
                    if layout.size.width < 440 {
                        Text(p.text("Accts", "帳號")).tag("accounts").help(p.text("Accounts", "帳號"))
                        Text(p.text("Rules", "規則")).tag("rules")
                        Text(p.text("Wake", "喚醒")).tag("wakeups").help(p.text("Wakeups", "喚醒"))
                        Text(p.text("Log", "紀錄")).tag("activity").help(p.text("Activity", "紀錄"))
                        Text(p.text("Setup", "設定")).tag("preferences").help(p.text("Settings", "設定"))
                    } else {
                        Text(p.text("Accounts", "帳號")).tag("accounts")
                        Text(p.text("Rules", "規則")).tag("rules")
                        Text(p.text("Wakeups", "喚醒")).tag("wakeups")
                        Text(p.text("Activity", "紀錄")).tag("activity")
                        Text(p.text("Settings", "設定")).tag("preferences")
                    }
                }.labelsHidden().pickerStyle(.segmented).padding(.horizontal, 18).padding(.vertical, 14)
                content(state).frame(maxHeight: .infinity)
                Divider().padding(.horizontal, 18)
                HStack(spacing: 6) {
                    Circle().fill(!store.online ? .orange : state.routingBlocked && state.routingEnabled ? .orange : p.tint).frame(width: 6, height: 6)
                    Text(store.online ? p.text("Local service", "本機服務") : p.text("Offline · cached view", "離線 · 快取畫面"))
                    Spacer()
                    if store.online {
                        Text("\(state.observedSessions) " + p.text("sessions", "個 session") + " · \(state.inflight) " + p.text("in flight", "個請求中"))
                    } else { Button(p.text("Reconnect", "重新連線")) { store.start() }.buttonStyle(.borderless) }
                }.font(.system(size: 10)).foregroundStyle(.secondary).padding(.horizontal, 18).padding(.vertical, 12)
            } else {
                VStack(spacing: 15) {
                    Image(systemName: "antenna.radiowaves.left.and.right").font(.system(size: 32)).foregroundStyle(p.tint)
                    Text(p.text("Connecting to the local service", "正在連接本機服務")).font(.headline)
                    Text(p.text("Requires official Claude Code and Homebrew Python 3.13.", "需要官方 Claude Code 與 Homebrew Python 3.13。")).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center)
                    Button(p.text("Start service", "啟動服務")) { store.start() }
                }.padding(24).frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .modifier(PanelViewport(size: layout.size))
        .background(Color(nsColor: .windowBackgroundColor).ignoresSafeArea())
        .tint(p.tint)
        .onExitCommand(perform: onClose)
        .sheet(item: $editing) { AccountEditor(store: store, account: $0.account, initialPage: $0.page).environmentObject(layout) }
        .sheet(isPresented: $adding) { AddAccountView(store: store).environmentObject(layout) }
        .alert(p.text("Action did not finish", "操作未完成"), isPresented: Binding(get: { store.error != nil && editing == nil && !adding && !guiding }, set: { if !$0 { store.error = nil } })) {
            Button(p.text("OK", "好")) { store.error = nil }
        } message: { Text(store.error ?? "") }
    }
    private var header: some View {
        HStack(spacing: 10) {
            Image(systemName: "person.2.circle.fill").font(.system(size: 28)).foregroundStyle(p.tint)
            VStack(alignment: .leading, spacing: 3) {
                Text("Claude Accounts").font(.system(size: 17, weight: .bold, design: .rounded))
            }
            Spacer(minLength: 0)
            if !guiding {
                Button { adding = true } label: { Label(p.text("Add", "新增"), systemImage: "person.badge.plus").font(.system(size: 12)) }.help(p.text("Add an account", "新增帳號")).disabled(!store.online)
            }
            Menu {
                if let step = store.state?.onboardingStep, step > 0 && step < 4 {
                    Button(p.text("Continue setup…", "繼續上次的設定…")) { guideStart = step; manualGuide = true }
                }
                Button(p.text("Setup & guided tour…", "首次設定與教學…")) { guideStart = 0; manualGuide = true }
                Button(p.text("Refresh local view", "更新本機畫面")) { store.refresh() }
                Button(p.text("Open private settings folder", "開啟私人設定資料夾")) { NSWorkspace.shared.open(store.directory) }
                Button(p.text("Read documentation", "使用說明")) {
                    if let resources = Bundle.main.resourceURL { NSWorkspace.shared.open(resources.appendingPathComponent(p.isChinese ? "README.zh-Hant.md" : "README.md")) }
                }
                Divider()
                Button(p.text("Quit panel; keep service running", "關閉面板並保留背景服務")) { NSApplication.shared.terminate(nil) }
            } label: { Image(systemName: "ellipsis.circle") }.menuStyle(.borderlessButton).fixedSize()
        }.buttonStyle(.borderless).padding(.horizontal, 18).padding(.vertical, 12)
    }
    private func routeSummary(_ state: PanelState) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label(!store.online ? p.text("SERVICE OFFLINE", "服務離線") : !state.routingEnabled ? p.text("MONITORING", "監控模式") : state.routingBlocked ? p.text("ROUTING PAUSED", "轉送已暫停") : state.mode == "auto" ? p.text("AUTOMATIC", "自動切換") : p.text("MANUAL SELECTION", "手動指定"), systemImage: !store.online ? "wifi.slash" : !state.routingEnabled ? "chart.bar" : state.routingBlocked ? "pause.circle" : state.mode == "auto" ? "arrow.triangle.2.circlepath" : "hand.point.up.left")
                    .font(.system(size: 10, weight: .bold)).foregroundStyle(state.routingBlocked && state.routingEnabled ? .orange : p.tint)
                Spacer()
                if state.mode == "manual" { Button(p.text("Resume auto", "恢復自動")) { store.act("auto") }.controlSize(.small) }
                if !state.accounts.isEmpty {
                    if !state.routingEnabled && !state.accounts.contains(where: { $0.config.enabled && $0.config.routeSessions }) {
                        Button(p.text("Set up routing…", "設定轉送…")) {
                            if let account = state.active ?? state.accounts.first {
                                editing = AccountEdit(account: account, page: "profile")
                            }
                        }.controlSize(.small).disabled(!store.online)
                    } else {
                        Button(state.routingEnabled ? p.text("Disable routing", "停用轉送") : p.text("Enable routing", "啟用轉送")) { store.act(state.routingEnabled ? "deactivate" : "activate") }.controlSize(.small).disabled(!store.online)
                    }
                }
            }
            Text(state.active?.config.name ?? p.text("No account selected", "尚未選取帳號")).font(.system(size: tab == "accounts" ? 21 : 14, weight: .bold, design: .rounded)).lineLimit(1)
            if tab == "accounts" || !store.online || (state.routingEnabled && state.routingBlocked) {
            Text(!store.online ? p.text("Cached state. Reconnect before changing accounts; unsaved drafts are kept.", "目前顯示快取。切換帳號前請重新連線，尚未儲存的輸入會保留。") : state.routingEnabled ? (state.lastDecision == "keep-current" ? "" : statusLabel(state.lastDecision, p) + " · ") + p.text("Next requests use this account. Active replies keep their account.", "新請求套用此帳號，回覆中的請求保留原帳號。") : p.text("Monitoring keeps existing connections. Set up routing to choose which profiles follow the shared selection.", "監控模式維持原連線。按設定轉送，選擇要跟隨共用帳號的目錄。"))
                .font(.system(size: 12)).foregroundStyle(Color.primary.opacity(0.76)).fixedSize(horizontal: false, vertical: true)
            }
            if state.restorePending { Label(p.text("Settings restoration needs attention. Keep the app data and retry uninstall.", "部分設定尚待還原，請保留資料並重試解除安裝。"), systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.orange) }
        }.padding(14).frame(maxWidth: .infinity, alignment: .leading).background(p.tint.opacity(0.075), in: RoundedRectangle(cornerRadius: 13)).padding(.horizontal, 18)
    }
    @ViewBuilder private func content(_ state: PanelState) -> some View {
        if tab == "rules" { RulesView(store: store, state: state) }
        else if tab == "preferences" { PreferencesView(store: store, state: state) }
        else {
            ScrollView {
                VStack(alignment: .leading, spacing: 13) {
                    if state.accounts.isEmpty {
                        VStack(spacing: 13) {
                            Image(systemName: "person.crop.circle.badge.plus").font(.system(size: 35)).foregroundStyle(p.tint)
                            Text(p.text("Add your first subscription", "加入第一個訂閱帳號")).font(.headline)
                            Text(p.text("Use an existing Claude profile or create a separate login. Wakeups and shared routing start disabled.", "匯入既有 Claude 設定目錄，或建立獨立登入。喚醒與共用轉送預設關閉。"))
                                .font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.center)
                            Button(p.text("Add account…", "新增帳號…")) { adding = true }.buttonStyle(.borderedProminent)
                        }.padding(20).frame(maxWidth: .infinity)
                    } else if tab == "wakeups" {
                        Toggle(p.text("Run configured wakeup schedules", "執行各帳號喚醒排程"), isOn: Binding(get: { state.schedulingEnabled }, set: { store.act("update-config", extra: ["settings": ["schedulingEnabled": $0]]) }))
                        Text(p.text("Each account has its own timezone and schedule. Wakeups use a small amount of quota; sleeping Macs do not catch up missed slots.", "每個帳號有獨立時區與排程。喚醒會消耗少量額度；電腦睡眠時不補發。"))
                            .font(.system(size: 11)).foregroundStyle(.secondary)
                        ForEach(state.accounts) { account in
                            VStack(alignment: .leading, spacing: 9) {
                                let wake = account.config.wakeup
                                let zone = WakeupTime.zone(wake.timeZone)
                                HStack {
                                    Text(account.config.name).font(.headline)
                                    Spacer()
                                    if !wake.enabled || !account.config.enabled {
                                        Text(p.text("Off", "已關閉")).foregroundStyle(.secondary)
                                    } else if !state.schedulingEnabled {
                                        Text(p.text("Paused", "排程暫停")).foregroundStyle(.secondary)
                                    } else {
                                        Text(p.text("Scheduled", "已排程")).foregroundStyle(.secondary)
                                    }
                                }
                                Label(wake.times.isEmpty ? p.text("No scheduled times", "未設定排程時間") : wake.times.joined(separator: " · "), systemImage: "clock")
                                    .font(.system(size: 15, design: .monospaced))
                                Text((WakeupTime.zoneLabel(wake.timeZone, chinese: p.isChinese) ?? wake.timeZone) + " · " + wake.model)
                                    .font(.caption).foregroundStyle(.secondary)
                                if let last = account.lastWakeup, let zone {
                                    let time = WakeupTime.resultTime(last.time, in: zone)
                                    Text(p.text("Latest result", "最近結果") + " · " + time + " · " + statusLabel(last.status, p))
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                                HStack {
                                    Button(p.text("Edit schedule…", "編輯排程…")) { editing = AccountEdit(account: account, page: "wakeup") }
                                    Spacer()
                                    Button(p.text("Wake now", "立即喚醒")) { store.act("wakeup", account: account.id) }.disabled(account.wakeupRunning || !account.config.enabled)
                                }.controlSize(.small)
                            }.padding(14).background(Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 12))
                        }
                    } else if tab == "activity" {
                        if state.events.isEmpty { Text(p.text("Activity will appear here.", "操作紀錄會顯示於此。")).foregroundStyle(.secondary) }
                        ForEach(state.events.reversed()) { event in
                            HStack(alignment: .top, spacing: 10) {
                                Image(systemName: event.kind == "switch" ? "arrow.triangle.swap" : event.kind == "wakeup" ? "sun.max" : "person.crop.circle.badge.exclamationmark").foregroundStyle(p.tint)
                                VStack(alignment: .leading, spacing: 4) { Text(statusLabel(event.message, p)).font(.system(size: 12)); Text(dateLabel(event.time, p)).font(.system(size: 10)).foregroundStyle(.secondary) }
                            }
                        }
                    } else {
                        HStack { Text(p.text("SUBSCRIPTION PROFILES", "訂閱帳號")).font(.system(size: 10, weight: .bold)).foregroundStyle(.secondary); Spacer(); Text(p.usageDisplay == "remaining" ? p.text("Remaining", "剩餘用量") : p.text("Used", "已使用")).font(.system(size: 10)).foregroundStyle(.secondary) }
                        ForEach(state.accounts) { account in
                            AccountCard(store: store, account: account, state: state) { editing = AccountEdit(account: account, page: "profile") }
                        }
                        Button(p.text("Add another account…", "新增其他帳號…")) { adding = true }.buttonStyle(.borderless)
                        if state.accounts.count == 1 { Text(p.text("Add a second account to use automatic fallback. You can monitor this account on its own.", "加入第二個帳號後才能自動遞補；目前可單獨監控此帳號。")).font(.callout).foregroundStyle(.secondary) }
                        Text(p.text("Usage is checked every \(state.pollSeconds / 60) min, slower after a rate limit; response headers update sooner.", "每 \(state.pollSeconds / 60) 分鐘查詢用量，被限流後會自動放慢；模型回覆標頭可提早更新。"))
                            .font(.system(size: 10)).foregroundStyle(.secondary)
                    }
                }.padding(.horizontal, 18).padding(.bottom, 16)
            }
        }
    }
}
