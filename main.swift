import AppKit
import SwiftUI
import Foundation

struct UsageWindow: Decodable {
    var usedPercentage: Double
    var resetsAt: Double?
    var observedAt: Double
    var notStarted: Bool
}
struct WakeupSettings: Decodable {
    var enabled: Bool
    var times: [String]
    var weekdays: [Int]
    var skipActiveWindow: Bool
    var model: String
    var prompt: String
}
struct WakeupResult: Decodable { var time: Double; var success: Bool }
struct AccountRecord: Identifiable, Decodable {
    var id: String
    var name: String
    var configDir: String?
    var priority: Int
    var enabled: Bool
    var thresholdFiveHour: Int?
    var thresholdSevenDay: Int?
    var wakeup: WakeupSettings
    var email: String?
    var organization: String?
    var authStatus: String
    var authError: String?
    var usage: [String: UsageWindow]
    var lastUsageAt: Double?
    var usageError: String?
    var wakeupRunning: Bool
    var lastWakeup: WakeupResult?
    var loginRunning: Bool
}
struct PanelEvent: Identifiable, Decodable { var id: String; var time: Double; var kind: String; var message: String; var accountId: String? }
struct PanelState: Decodable {
    var mode: String
    var activeAccount: String
    var preferredAccount: String
    var thresholdFiveHour: Int
    var thresholdSevenDay: Int
    var returnAfterReset: Bool
    var includeModelLimits: Bool
    var pollSeconds: Int
    var accounts: [AccountRecord]
    var events: [PanelEvent]
    var inflight: Int
    var observedSessions: Int
    var lastDecision: String
    var updatedAt: Double
    var refreshing: Bool
    var routingEnabled: Bool
    var active: AccountRecord? { accounts.first { $0.id == activeAccount } }
}

final class PanelStore: ObservableObject {
    @Published var state: PanelState?
    @Published var online = false
    @Published var error: String?
    var onChange: (() -> Void)?
    private var timer: Timer?
    private var fetching = false
    let directory = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Claude Account Panel")
    private let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 8
        config.urlCache = nil
        return URLSession(configuration: config)
    }()

    func start() {
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.refresh() }
        timer?.tolerance = 1
    }

    func request(_ action: [String: Any]? = nil, completion: ((Bool) -> Void)? = nil) {
        do {
            let connection = try JSONSerialization.jsonObject(with: Data(contentsOf: directory.appendingPathComponent("connection.json"))) as? [String: Any]
            guard let port = connection?["port"] as? Int, let token = connection?["controlToken"] as? String,
                  let url = URL(string: "http://127.0.0.1:\(port)/" + (action == nil ? "state" : "action")) else { throw URLError(.cannotConnectToHost) }
            var request = URLRequest(url: url)
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
            if let action {
                request.httpMethod = "POST"
                request.setValue("application/json", forHTTPHeaderField: "Content-Type")
                request.httpBody = try JSONSerialization.data(withJSONObject: action)
            }
            session.dataTask(with: request) { [weak self] data, response, failure in
                DispatchQueue.main.async {
                    guard let self else { return }
                    defer { self.fetching = false; self.onChange?() }
                    guard let data, let response = response as? HTTPURLResponse, failure == nil else {
                        self.online = false
                        if action != nil { self.error = "無法連接本機帳號服務，請稍後再試。" }
                        completion?(false)
                        return
                    }
                    guard response.statusCode == 200 else {
                        let body = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
                        self.error = body?["error"] as? String ?? "操作未完成。"
                        completion?(false)
                        return
                    }
                    do {
                        self.state = try JSONDecoder().decode(PanelState.self, from: data)
                        self.online = true
                        completion?(true)
                    } catch {
                        self.online = false
                        if action != nil { self.error = "服務回覆格式無法讀取。" }
                        completion?(false)
                    }
                }
            }.resume()
        } catch {
            DispatchQueue.main.async {
                self.fetching = false
                self.online = false
                self.onChange?()
                if action != nil { self.error = "帳號服務尚未啟動。" }
                completion?(false)
            }
        }
    }

    func refresh() {
        guard !fetching else { return }
        fetching = true
        request()
    }

    func act(_ action: String, account: String? = nil) {
        var body: [String: Any] = ["action": action]
        if let account { body["accountId"] = account }
        request(body)
    }

    func saveAccount(_ account: AccountRecord, completion: ((Bool) -> Void)? = nil) {
        let body: [String: Any] = [
            "action": "save-account", "accountId": account.id, "name": account.name,
            "priority": account.priority,
            "thresholdFiveHour": account.thresholdFiveHour.map { $0 as Any } ?? NSNull(),
            "thresholdSevenDay": account.thresholdSevenDay.map { $0 as Any } ?? NSNull(),
            "wakeupEnabled": account.wakeup.enabled, "times": account.wakeup.times, "weekdays": account.wakeup.weekdays,
            "skipActiveWindow": account.wakeup.skipActiveWindow, "model": account.wakeup.model, "prompt": account.wakeup.prompt,
        ]
        request(body, completion: completion)
    }
}

func dateLabel(_ seconds: Double) -> String {
    Date(timeIntervalSince1970: seconds).formatted(.dateTime.month().day().hour().minute())
}
func ageLabel(_ seconds: Double?) -> String {
    guard let seconds else { return "尚未取得用量" }
    let age = max(0, Int(Date().timeIntervalSince1970 - seconds))
    if age < 10 { return "剛剛更新" }
    if age < 60 { return "\(age) 秒前更新" }
    return "\(age / 60) 分鐘前更新"
}

struct WindowRow: View {
    let title: String
    let window: UsageWindow?
    let threshold: Int
    var stale: Bool {
        guard let window else { return true }
        return Date().timeIntervalSince1970 - window.observedAt > 180 || (window.resetsAt.map { $0 < Date().timeIntervalSince1970 } ?? false)
    }
    var color: Color {
        guard let window, !stale else { return .secondary }
        if window.usedPercentage >= Double(threshold) { return .orange }
        return .accentColor
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack {
                Text(title).foregroundStyle(.secondary)
                Spacer()
                if let window {
                    Text("\(Int(window.usedPercentage.rounded()))%").monospacedDigit().fontWeight(.medium)
                    if stale { Text("待更新").font(.caption2).foregroundStyle(.secondary) }
                } else { Text("—").foregroundStyle(.secondary) }
            }.font(.caption)
            ProgressView(value: min(window?.usedPercentage ?? 0, 100), total: 100).tint(color)
            if let reset = window?.resetsAt {
                HStack {
                    Text(reset > Date().timeIntervalSince1970 ? "重設 \(dateLabel(reset))" : "重設時間已到，等待確認")
                    Spacer()
                    if reset > Date().timeIntervalSince1970 {
                        Text(Date(timeIntervalSince1970: reset), style: .relative)
                    }
                }.font(.caption2).foregroundStyle(.tertiary)
            } else if window != nil {
                Text("此時段尚未啟動").font(.caption2).foregroundStyle(.tertiary)
            }
        }
    }
}

struct AccountCard: View {
    @Environment(\.colorScheme) private var colorScheme
    @ObservedObject var store: PanelStore
    let account: AccountRecord
    let state: PanelState
    let edit: () -> Void
    var selected: Bool { state.activeAccount == account.id }
    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack(alignment: .top, spacing: 9) {
                Image(systemName: selected ? "person.crop.circle.fill.badge.checkmark" : "person.crop.circle")
                    .font(.title2).foregroundStyle(selected ? Color.orange : .secondary)
                VStack(alignment: .leading, spacing: 3) {
                    HStack {
                        Text(account.name).font(.system(.subheadline, weight: .semibold)).lineLimit(1)
                        if selected {
                            Text("使用中").font(.caption2.bold()).foregroundStyle(.black)
                                .padding(.horizontal, 7).padding(.vertical, 3)
                                .background(Capsule().fill(Color.orange))
                        }
                    }
                    Text(account.email ?? (account.loginRunning ? "請在瀏覽器完成登入" : "等待登入資訊"))
                        .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer(minLength: 0)
                Menu {
                    Button("帳號與喚醒設定…", action: edit)
                    Button("重新登入…") { store.act("login", account: account.id) }
                    Button("同步登入狀態") { store.act("authorize", account: account.id) }
                    Divider()
                    Button("移除管理（保留登入與對話）") { store.act("remove-account", account: account.id) }
                        .disabled(selected)
                } label: { Image(systemName: "ellipsis.circle") }.menuStyle(.borderlessButton).fixedSize()
            }
            if account.authStatus != "ready" {
                HStack {
                    Text(account.authError ?? (account.loginRunning ? "等待瀏覽器登入完成" : "確認登入中…"))
                        .font(.caption).foregroundStyle(.orange)
                    Spacer()
                    if account.authStatus == "needs-attention" {
                        Button("同步") { store.act("authorize", account: account.id) }.controlSize(.small)
                    }
                }
            }
            HStack(alignment: .top, spacing: 22) {
                WindowRow(title: "5 小時", window: account.usage["five_hour"], threshold: account.thresholdFiveHour ?? state.thresholdFiveHour)
                WindowRow(title: "7 天", window: account.usage["seven_day"], threshold: account.thresholdSevenDay ?? state.thresholdSevenDay)
            }
            let extraKeys = account.usage.keys.filter { $0 != "five_hour" && $0 != "seven_day" }.sorted()
            if !extraKeys.isEmpty {
                DisclosureGroup("其他額度（\(extraKeys.count)）") {
                    VStack(spacing: 12) {
                        ForEach(extraKeys, id: \.self) { key in
                            WindowRow(title: key.replacingOccurrences(of: "seven_day_", with: "7 天 · ").replacingOccurrences(of: "_", with: " "), window: account.usage[key], threshold: account.thresholdSevenDay ?? state.thresholdSevenDay)
                        }
                    }.padding(.top, 8)
                }.font(.caption).foregroundStyle(.secondary)
            }
            if let error = account.usageError {
                if error == "用量查詢暫時受限；稍後自動重試" {
                    VStack(alignment: .leading, spacing: 3) {
                        Label("用量查詢暫時限流（HTTP 429）", systemImage: "info.circle")
                        Text("保留上次成功數值，稍後自動重試。")
                    }.font(.caption2).foregroundStyle(.secondary)
                        .help("這是用量查詢服務的頻率限制。模型回覆仍能提供新的用量資訊；額度是否可用以實際用量與模型服務回覆為準。")
                } else {
                    Text(error).font(.caption2).foregroundStyle(.orange)
                }
            }
            HStack {
                Text(ageLabel(account.lastUsageAt)).font(.caption2).foregroundStyle(.tertiary)
                Spacer()
                Button(account.wakeupRunning ? "喚醒中…" : "立即喚醒") { store.act("wakeup", account: account.id) }
                    .disabled(account.wakeupRunning || account.loginRunning).controlSize(.small)
                Button(selected && state.mode == "manual" ? "已手動指定" : "手動使用") { store.act("select", account: account.id) }
                    .disabled(account.loginRunning).controlSize(.small)
            }
        }
        .padding(15)
        .background(RoundedRectangle(cornerRadius: 12).fill(selected ? Color.orange.opacity(colorScheme == .dark ? 0.28 : 0.24) : Color(nsColor: .controlBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(selected ? Color.orange.opacity(0.9) : Color.primary.opacity(0.08), lineWidth: selected ? 2 : 1))
    }
}

struct RulesView: View {
    @ObservedObject var store: PanelStore
    let state: PanelState
    @State private var preferred = "personal"
    @State private var fiveHour = 90
    @State private var sevenDay = 90
    @State private var returnAfterReset = true
    @State private var includeModelLimits = true
    @State private var interval = 60
    @State private var saved = false
    var body: some View {
        Form {
            Section("自動選擇") {
                Picker("優先帳號", selection: $preferred) {
                    ForEach(state.accounts) { Text($0.name).tag($0.id) }
                }
                Stepper("5 小時切換門檻：\(fiveHour)%", value: $fiveHour, in: 1...100)
                Stepper("7 天切換門檻：\(sevenDay)%", value: $sevenDay, in: 1...100)
                Toggle("優先帳號 reset 後自動切回", isOn: $returnAfterReset)
                Toggle("同時檢查個別模型的週額度", isOn: $includeModelLimits)
                Text("任一額度達門檻即尋找下一個可用帳號；其他帳號依優先順序遞補。帳號可以單獨覆寫門檻。")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section("用量更新") {
                Picker("查詢間隔", selection: $interval) {
                    Text("30 秒").tag(30); Text("1 分鐘").tag(60); Text("2 分鐘").tag(120); Text("5 分鐘").tag(300)
                }
                Text("模型回覆會即時更新用量；查詢受限時遵守服務端的重試時間。缺少用量時不會當作 0%。")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section {
                Text("手動指定會暫停自動切換，直到按下「恢復自動」。全部帳號達到門檻時，自動模式會暫停新的模型請求。")
                    .font(.caption).foregroundStyle(.secondary)
                HStack {
                    Spacer()
                    Button(saved ? "已儲存" : "儲存規則") {
                        store.request(["action": "rules", "preferredAccount": preferred, "thresholdFiveHour": fiveHour, "thresholdSevenDay": sevenDay, "returnAfterReset": returnAfterReset, "pollSeconds": interval, "includeModelLimits": includeModelLimits]) { success in saved = success }
                    }.buttonStyle(.borderedProminent)
                }
            }
        }.formStyle(.grouped)
        .onAppear {
            preferred = state.preferredAccount; fiveHour = state.thresholdFiveHour; sevenDay = state.thresholdSevenDay
            returnAfterReset = state.returnAfterReset; interval = state.pollSeconds; includeModelLimits = state.includeModelLimits
        }
    }
}

final class PanelLayout: ObservableObject {
    @Published var size = PanelPlacement.preferredSize
}

final class MenuAnchorWindow: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

struct AccountEditor: View {
    @ObservedObject var store: PanelStore
    @EnvironmentObject var layout: PanelLayout
    @Environment(\.dismiss) var dismiss
    @State var account: AccountRecord
    @State private var times = ""
    @State private var customThreshold = false
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("帳號與喚醒設定").font(.title3.bold()).padding(20)
            Form {
                Section("帳號") {
                    TextField("顯示名稱", text: $account.name)
                    Stepper("遞補順序：\(account.priority)（數字越小越優先）", value: $account.priority, in: 0...100)
                    Toggle("此帳號使用獨立切換門檻", isOn: $customThreshold)
                    if customThreshold {
                        Stepper("5 小時：\(account.thresholdFiveHour ?? 90)%", value: Binding(get: { account.thresholdFiveHour ?? 90 }, set: { account.thresholdFiveHour = $0 }), in: 1...100)
                        Stepper("7 天：\(account.thresholdSevenDay ?? 90)%", value: Binding(get: { account.thresholdSevenDay ?? 90 }, set: { account.thresholdSevenDay = $0 }), in: 1...100)
                    }
                }
                Section("喚醒排程 · 電腦本地時間") {
                    Toggle("啟用排程", isOn: $account.wakeup.enabled)
                    TextField("時間（以逗號分隔）", text: $times, prompt: Text("05:00, 10:00, 15:00"))
                    HStack(spacing: 5) {
                        ForEach(0..<7) { day in
                            Toggle(["一", "二", "三", "四", "五", "六", "日"][day], isOn: Binding(get: { account.wakeup.weekdays.contains(day) }, set: { enabled in
                                account.wakeup.weekdays.removeAll { $0 == day }
                                if enabled { account.wakeup.weekdays.append(day) }
                            })).toggleStyle(.button).controlSize(.small)
                        }
                    }
                    Toggle("5 小時時段已啟動時略過喚醒", isOn: $account.wakeup.skipActiveWindow)
                    TextField("喚醒模型", text: $account.wakeup.model)
                    TextField("喚醒訊息", text: $account.wakeup.prompt, axis: .vertical).lineLimit(2...4)
                    Text("每次喚醒發送一則短訊息，計入此帳號額度。睡眠期間不會強制喚醒 Mac，也不會補發錯過的排程。")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }.formStyle(.grouped)
            HStack {
                Button("取消") { dismiss() }.keyboardShortcut(.cancelAction)
                Spacer()
                Button("儲存") {
                    account.wakeup.times = times.split(separator: ",").map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
                    if !customThreshold { account.thresholdFiveHour = nil; account.thresholdSevenDay = nil }
                    store.saveAccount(account) { success in if success { dismiss() } }
                }.buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction)
            }.padding(18)
        }.frame(width: min(480, max(220, layout.size.width - 20)),
                height: min(640, max(220, layout.size.height - 24)))
        .onAppear { times = account.wakeup.times.joined(separator: ", "); customThreshold = account.thresholdFiveHour != nil || account.thresholdSevenDay != nil }
    }
}

struct PanelView: View {
    @ObservedObject var store: PanelStore
    @EnvironmentObject var layout: PanelLayout
    var onClose: () -> Void
    @State private var tab = "accounts"
    @State private var editing: AccountRecord?
    @State private var adding = false
    @State private var newName = ""
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 9) {
                Image(systemName: "person.2.badge.gearshape.fill").font(.title2).foregroundStyle(Color.accentColor)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Claude Accounts").font(.system(.title3, design: .rounded, weight: .bold))
                    Text("帳號、用量與喚醒控制").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button { store.act("refresh") } label: { Image(systemName: "arrow.clockwise") }.buttonStyle(.borderless).help("更新所有帳號用量；查詢限流時會遵守重試間隔")
                Menu {
                    Button("開啟使用說明") {
                        NSWorkspace.shared.open(FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("ClaudeAccountPanel/README.md"))
                    }
                    Button("開啟設定資料夾") { NSWorkspace.shared.open(store.directory) }
                    Divider()
                    if store.state?.routingEnabled == true {
                        Button("停用全域切換，還原直接連線") { store.act("deactivate") }
                    } else {
                        Button("啟用全域帳號切換") { store.act("activate") }
                    }
                    Divider()
                    Button("關閉面板（背景服務持續運作）") { NSApplication.shared.terminate(nil) }
                } label: { Image(systemName: "gearshape") }.menuStyle(.borderlessButton).fixedSize()
            }.padding(18)
            if let state = store.state, store.online {
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Label(state.mode == "auto" ? "自動切換" : "手動指定", systemImage: state.mode == "auto" ? "arrow.triangle.2.circlepath" : "hand.raised")
                            .font(.caption.bold()).foregroundStyle(state.mode == "auto" ? Color.accentColor : .orange)
                        Spacer()
                        if state.mode == "manual" { Button("恢復自動") { store.act("auto") }.controlSize(.small) }
                        Text("\(state.inflight) 個請求進行中").font(.caption2).foregroundStyle(.secondary)
                    }
                    Text(state.active?.name ?? "尚未選擇帳號").font(.headline)
                    if state.routingEnabled {
                        Text("所有已接管的終端 session，從下一次模型請求套用；進行中的回覆保留原帳號。")
                            .font(.caption).foregroundStyle(.secondary)
                    } else {
                        HStack {
                            Text("目前僅監控，尚未更改 Claude Code 連線。").font(.caption).foregroundStyle(.secondary)
                            Spacer()
                            Button("啟用切換") { store.act("activate") }.controlSize(.small)
                        }
                    }
                    if state.lastDecision == "no-known-capacity" {
                        Text("目前沒有已確認低於門檻的備用帳號；請查看用量與登入狀態。")
                            .font(.caption).foregroundStyle(.orange)
                    }
                }.padding(14).frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.accentColor.opacity(0.07)).clipShape(RoundedRectangle(cornerRadius: 12)).padding(.horizontal, 16)
                Picker("面板", selection: $tab) {
                    Text("帳號").tag("accounts"); Text("切換規則").tag("rules"); Text("喚醒").tag("wakeup"); Text("紀錄").tag("events")
                }.pickerStyle(.segmented).padding(16)
                Group {
                    if tab == "accounts" {
                        ScrollView {
                            VStack(spacing: 12) {
                                ForEach(state.accounts) { account in
                                    AccountCard(store: store, account: account, state: state) { editing = account }
                                }
                                Button { newName = ""; adding = true } label: { Label("新增帳號並登入", systemImage: "plus") }.padding(.top, 4)
                                Text("上方選定帳號控制實際模型請求；CLI 的登入名稱與對話存放目錄仍保留原設定。")
                                    .font(.caption2).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 3)
                            }.padding(.horizontal, 16).padding(.bottom, 12)
                        }
                    } else if tab == "rules" {
                        RulesView(store: store, state: state)
                    } else if tab == "wakeup" {
                        ScrollView {
                            VStack(alignment: .leading, spacing: 15) {
                                Text("每個帳號獨立排程，直接喚醒指定帳號，不受目前全域選擇影響。")
                                    .font(.caption).foregroundStyle(.secondary)
                                ForEach(state.accounts) { account in
                                    VStack(alignment: .leading, spacing: 10) {
                                        HStack {
                                            Text(account.name).font(.subheadline.bold()); Spacer()
                                            Toggle("排程", isOn: Binding(get: { account.wakeup.enabled }, set: { value in var draft = account; draft.wakeup.enabled = value; store.saveAccount(draft) })).labelsHidden()
                                        }
                                        Label(account.wakeup.times.isEmpty ? "未設定時間" : account.wakeup.times.joined(separator: " · "), systemImage: "clock")
                                            .font(.subheadline.monospacedDigit())
                                        Text("週" + account.wakeup.weekdays.sorted().map { ["一", "二", "三", "四", "五", "六", "日"][$0] }.joined(separator: "、") + " · " + account.wakeup.model)
                                            .font(.caption).foregroundStyle(.secondary)
                                        if let last = account.lastWakeup {
                                            Text("上次：\(dateLabel(last.time)) · \(last.success ? "成功" : "未完成")").font(.caption2).foregroundStyle(.secondary)
                                        }
                                        HStack {
                                            Button("編輯排程…") { editing = account }
                                            Spacer()
                                            Button(account.wakeupRunning ? "喚醒中…" : "立即喚醒") { store.act("wakeup", account: account.id) }.disabled(account.wakeupRunning)
                                        }.controlSize(.small)
                                    }.padding(15).background(.background).clipShape(RoundedRectangle(cornerRadius: 12))
                                }
                                Text("喚醒會使用少量額度；它啟動使用時段，不會直接刷新或增加額度。Mac 睡眠時不會補發。")
                                    .font(.caption).foregroundStyle(.secondary)
                            }.padding(.horizontal, 16).padding(.bottom, 16)
                        }
                    } else {
                        ScrollView {
                            LazyVStack(alignment: .leading, spacing: 14) {
                                if state.events.isEmpty { Text("尚無紀錄").foregroundStyle(.secondary) }
                                ForEach(state.events) { event in
                                    HStack(alignment: .top, spacing: 10) {
                                        Image(systemName: event.kind == "switch" ? "arrow.triangle.swap" : event.kind == "wakeup" ? "sun.max" : "circle.dotted").foregroundStyle(Color.accentColor)
                                        VStack(alignment: .leading, spacing: 4) {
                                            Text(event.message).font(.caption)
                                            Text(dateLabel(event.time)).font(.caption2).foregroundStyle(.secondary)
                                        }
                                    }
                                }
                            }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 18).padding(.bottom, 16)
                        }
                    }
                }.frame(minHeight: 0, maxHeight: .infinity)
                Divider()
                HStack(spacing: 5) {
                    Circle().fill(.green).frame(width: 6, height: 6)
                    Text("本機服務運作中").font(.caption2)
                    Spacer()
                    Text("已觀察 \(state.observedSessions) 個 session · 每 \(state.pollSeconds) 秒查詢").font(.caption2).foregroundStyle(.secondary)
                }.padding(.horizontal, 18).padding(.vertical, 11)
            } else {
                VStack(spacing: 14) {
                    Image(systemName: "antenna.radiowaves.left.and.right.slash").font(.largeTitle).foregroundStyle(.secondary)
                    Text("正在連接本機帳號服務").font(.headline)
                    Text("服務啟動後會自動顯示已登入的帳號。").font(.caption).foregroundStyle(.secondary)
                    Button("重試") { store.refresh() }
                }.frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            // Let NSPopover own the outer clipping; fill its chevron and border region too.
            .background(Color(nsColor: .windowBackgroundColor).ignoresSafeArea())
            .onExitCommand(perform: onClose)
            .sheet(item: $editing) { AccountEditor(store: store, account: $0) }
            .sheet(isPresented: $adding) {
                VStack(alignment: .leading, spacing: 18) {
                    Text("新增 Claude 帳號").font(.title3.bold())
                    TextField("帳號顯示名稱", text: $newName)
                    Text("將建立獨立登入目錄，並開啟 Claude 官方網頁登入。請在瀏覽器選擇要加入的帳號。")
                        .font(.caption).foregroundStyle(.secondary)
                    HStack {
                        Button("取消") { adding = false }; Spacer()
                        Button("開啟登入") { store.request(["action": "add-account", "name": newName]) { success in if success { adding = false } } }
                            .buttonStyle(.borderedProminent).disabled(newName.trimmingCharacters(in: .whitespaces).isEmpty)
                    }
                }.padding(24).frame(width: min(430, max(220, layout.size.width - 32)))
            }
            .alert("操作未完成", isPresented: Binding(get: { store.error != nil }, set: { if !$0 { store.error = nil } })) {
                Button("知道了") { store.error = nil }
            } message: { Text(store.error ?? "") }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSPopoverDelegate {
    let store = PanelStore()
    let layout = PanelLayout()
    var statusItem: NSStatusItem!
    private let popover = NSPopover()
    private var anchorWindow: MenuAnchorWindow!
    private var observers: [NSObjectProtocol] = []
    private var presentationScreen: NSScreen?
    private var presentationSource = ""
    private var lastPopoverFrame = NSRect.zero
    private var lastContentFrame = NSRect.zero
    private var lastActualDisplay: NSNumber?

    func applicationDidFinishLaunching(_ notification: Notification) {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = statusItem.button {
            button.image = NSImage(systemSymbolName: "person.2.circle", accessibilityDescription: "Claude Accounts")
            button.image?.isTemplate = true
            button.title = " Claude —"
            button.target = self
            button.action = #selector(toggle)
        }
        // Give AppKit an anchor on the selected display. A replicated status-item button can
        // report its original display instead of the menu bar that was actually clicked.
        anchorWindow = MenuAnchorWindow(contentRect: NSRect(x: 0, y: 0, width: 2, height: 1),
                                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        anchorWindow.isReleasedWhenClosed = false
        anchorWindow.level = .statusBar
        anchorWindow.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary, .transient]
        anchorWindow.isOpaque = false
        anchorWindow.backgroundColor = .clear
        anchorWindow.hasShadow = false
        anchorWindow.ignoresMouseEvents = true
        anchorWindow.isMovable = false
        anchorWindow.contentView = NSView(frame: NSRect(x: 0, y: 0, width: 2, height: 1))
        let hosting = NSHostingController(rootView: PanelView(store: store, onClose: { [weak self] in self?.hidePopover() }).environmentObject(layout))
        hosting.sizingOptions = []
        popover.hasFullSizeContent = true
        popover.contentViewController = hosting
        popover.behavior = .transient
        popover.animates = true
        popover.delegate = self
        observers.append(NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.hidePopover() })
        observers.append(NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.activeSpaceDidChangeNotification, object: nil, queue: .main) { [weak self] _ in self?.hidePopover() })
        store.onChange = { [weak self] in self?.updateTitle() }
        store.start()
        if CommandLine.arguments.contains("--show") { DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self.show(followMouse: false) } }
    }

    func updateTitle() {
        guard let state = store.state, store.online, let account = state.active else { statusItem.button?.title = " Claude —"; return }
        let code = account.id == "personal" ? "P" : account.id == "work" ? "B" : String(account.name.prefix(1)).uppercased()
        let percentage = account.usage["five_hour"].map { "\(Int($0.usedPercentage.rounded()))%" } ?? "—"
        statusItem.button?.title = " \(code) \(percentage)" + (state.mode == "manual" ? " ⏸" : "")
        statusItem.button?.toolTip = "Claude Accounts · \(account.name)\n\(state.mode == "auto" ? "自動切換" : "手動指定") · \(ageLabel(account.lastUsageAt))"
    }

    @objc func toggle() {
        let screen = targetScreen(followMouse: true)
        if popover.isShown, screenID(presentationScreen) == screenID(screen) { hidePopover() }
        else { show(followMouse: true) }
    }

    private func screenID(_ screen: NSScreen?) -> NSNumber? {
        screen?.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber
    }

    private func targetScreen(followMouse: Bool) -> NSScreen? {
        let screens = NSScreen.screens
        let focused = NSScreen.main
        if !followMouse, let focused { return focused }
        let fallback = screens.firstIndex { screenID($0) == screenID(focused) }
        guard let index = PanelPlacement.screenIndex(containing: NSEvent.mouseLocation, frames: screens.map(\.frame), fallback: fallback) else { return nil }
        return screens[index]
    }

    private func usableFrame(_ screen: NSScreen) -> NSRect {
        var frame = screen.visibleFrame
        frame.size.height = max(1, min(frame.maxY, screen.frame.maxY - screen.safeAreaInsets.top) - frame.minY)
        return frame
    }

    func show(followMouse: Bool) {
        guard let screen = targetScreen(followMouse: followMouse), let anchor = anchorWindow.contentView else { return }
        if popover.isShown {
            popover.animates = false
            popover.close()
        }
        let visible = usableFrame(screen)
        var anchorX = followMouse ? NSEvent.mouseLocation.x : visible.maxX - 32
        if let button = statusItem.button, let window = button.window, screenID(window.screen) == screenID(screen) {
            anchorX = window.convertToScreen(button.convert(button.bounds, to: nil)).midX
        }
        let point = PanelPlacement.anchorPoint(in: visible, preferredX: anchorX)
        let size = PanelPlacement.contentSize(in: visible)
        presentationScreen = screen
        presentationSource = followMouse ? "menu-click" : "focused-screen"
        layout.size = size
        popover.contentViewController?.preferredContentSize = size
        popover.contentViewController?.view.setFrameSize(size)
        popover.contentSize = size
        anchorWindow.setFrame(NSRect(x: point.x - 1, y: point.y, width: 2, height: 1), display: false)
        anchorWindow.orderFrontRegardless()
        store.refresh()
        popover.animates = true
        popover.show(relativeTo: anchor.bounds, of: anchor, preferredEdge: .minY)
        popover.contentViewController?.view.window?.makeKey()
    }

    func hidePopover() { popover.performClose(nil) }
    func popoverShouldDetach(_ popover: NSPopover) -> Bool { false }
    func popoverDidShow(_ notification: Notification) { recordPlacement() }
    func popoverDidClose(_ notification: Notification) {
        if !popover.isShown { anchorWindow.orderOut(nil); recordPlacement() }
    }

    private func recordPlacement() {
        guard let screen = presentationScreen else { return }
        if let content = popover.contentViewController?.view, let window = content.window, popover.isShown {
            lastPopoverFrame = window.frame
            lastContentFrame = window.convertToScreen(content.convert(content.bounds, to: nil))
            lastActualDisplay = screenID(window.screen)
        }
        func rectangle(_ frame: NSRect) -> [String: Double] {
            ["x": frame.minX, "y": frame.minY, "width": frame.width, "height": frame.height]
        }
        let details: [String: Any] = [
            "presentation": "native-menu-popover", "detachable": false,
            "fullSizeContent": popover.hasFullSizeContent, "backgroundMode": "single-native-clipped-surface",
            "source": presentationSource, "visible": popover.isShown,
            "targetDisplay": screenID(screen)?.intValue ?? -1,
            "actualDisplay": lastActualDisplay?.intValue ?? -1,
            "screenName": screen.localizedName,
            "visibleFrame": rectangle(usableFrame(screen)), "panelFrame": rectangle(lastPopoverFrame),
            "contentFrame": rectangle(lastContentFrame),
            "fitsVisibleFrame": usableFrame(screen).contains(lastContentFrame),
        ]
        if let data = try? JSONSerialization.data(withJSONObject: details, options: .prettyPrinted) {
            try? data.write(to: store.directory.appendingPathComponent("panel-layout.json"), options: .atomic)
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { show(followMouse: false); return true }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.setActivationPolicy(.accessory)
application.delegate = delegate
application.run()
