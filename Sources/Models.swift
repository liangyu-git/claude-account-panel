import AppKit
import SwiftUI

struct Preferences: Codable, Equatable {
    var appearance = "system", accent = "mint", activeHighlight = "orange", language = "system"
    var density = "comfortable", usageDisplay = "used", statusLabel = "short"
    var statusMetrics = ["five_hour"]
    var showStatusIcon = true, showResetCountdown = false, reducedMotion = false, launchAtLogin = false
    var panelWidth = 500, panelMaxHeight = 720
    var notifications = ["switch": false, "authFailure": false, "wakeupFailure": false]
    var payload: [String: Any] { (try? JSONSerialization.jsonObject(with: JSONEncoder().encode(self))) as? [String: Any] ?? [:] }
    var isChinese: Bool { language == "zh-Hant" || (language == "system" && Locale.preferredLanguages.first?.hasPrefix("zh") == true) }
    func text(_ en: String, _ zh: String) -> String { isChinese ? zh : en }
    var tint: Color { Color.named(accent) }
    func colorName(_ value: String) -> String {
        let names = ["mint": "薄荷", "blue": "藍色", "violet": "紫色", "amber": "琥珀", "rose": "玫瑰", "slate": "灰色"]
        return isChinese ? names[value] ?? value : value.capitalized
    }
}

extension Color {
    static func named(_ value: String) -> Color {
        switch value { case "blue": return .blue; case "violet": return .purple; case "amber": return .orange; case "rose": return .pink; case "slate": return .gray; default: return .mint }
    }
}

struct WakeupConfig: Codable {
    var enabled: Bool
    var times: [String]
    var weekdays: [Int]
    var timeZone: String
    var skipActiveWindow: Bool
    var model: String
    var prompt: String
    var timeoutSeconds: Int
}

struct AccountConfig: Codable, Identifiable {
    var id: String, name: String, shortLabel: String, color: String
    var configDir: String?
    var enabled: Bool, routeSessions: Bool
    var statusLineEnabled: Bool?
    var priority: Int
    var thresholdFiveHour: Int?, thresholdSevenDay: Int?
    var wakeup: WakeupConfig
    var payload: [String: Any] {
        var value = (try? JSONSerialization.jsonObject(with: JSONEncoder().encode(self))) as? [String: Any] ?? [:]
        value["configDir"] = configDir.map { $0 as Any } ?? NSNull()
        value["thresholdFiveHour"] = thresholdFiveHour.map { $0 as Any } ?? NSNull()
        value["thresholdSevenDay"] = thresholdSevenDay.map { $0 as Any } ?? NSNull()
        value["statusLineEnabled"] = statusLineEnabled ?? false
        return value
    }
}

struct UsageWindow: Decodable {
    var usedPercentage: Double
    var resetsAt: Double?
    var observedAt: Double
    var notStarted: Bool
}
struct WakeupResult: Decodable { var time: Double; var success: Bool; var status: String }
struct Account: Decodable, Identifiable {
    var config: AccountConfig
    var id: String { config.id }
    var authStatus: String, routeStatus: String
    var email: String?, organization: String?, authError: String?, usageError: String?, queryStatus: String?
    var pendingPrincipal: String?, pendingEmail: String?, pendingOrganization: String?
    var usage: [String: UsageWindow]
    var lastUsageAt: Double?, nextFetchAt: Double?
    var wakeupRunning: Bool, loginRunning: Bool, queryRunning: Bool
    var lastWakeup: WakeupResult?
    var sharedQuotaWith: [String]
    enum CodingKeys: String, CodingKey {
        case authStatus, routeStatus, email, organization, authError, usageError, queryStatus, usage
        case lastUsageAt, nextFetchAt, wakeupRunning, loginRunning, queryRunning, lastWakeup, sharedQuotaWith
        case pendingPrincipal, pendingEmail, pendingOrganization
    }
    init(from decoder: Decoder) throws {
        config = try AccountConfig(from: decoder)
        let c = try decoder.container(keyedBy: CodingKeys.self)
        authStatus = try c.decode(String.self, forKey: .authStatus); routeStatus = try c.decode(String.self, forKey: .routeStatus)
        email = try c.decodeIfPresent(String.self, forKey: .email); organization = try c.decodeIfPresent(String.self, forKey: .organization)
        authError = try c.decodeIfPresent(String.self, forKey: .authError); usageError = try c.decodeIfPresent(String.self, forKey: .usageError)
        queryStatus = try c.decodeIfPresent(String.self, forKey: .queryStatus); usage = try c.decode([String: UsageWindow].self, forKey: .usage)
        pendingPrincipal = try c.decodeIfPresent(String.self, forKey: .pendingPrincipal)
        pendingEmail = try c.decodeIfPresent(String.self, forKey: .pendingEmail); pendingOrganization = try c.decodeIfPresent(String.self, forKey: .pendingOrganization)
        lastUsageAt = try c.decodeIfPresent(Double.self, forKey: .lastUsageAt); nextFetchAt = try c.decodeIfPresent(Double.self, forKey: .nextFetchAt)
        wakeupRunning = try c.decode(Bool.self, forKey: .wakeupRunning); loginRunning = try c.decode(Bool.self, forKey: .loginRunning)
        queryRunning = try c.decode(Bool.self, forKey: .queryRunning); lastWakeup = try c.decodeIfPresent(WakeupResult.self, forKey: .lastWakeup)
        sharedQuotaWith = try c.decode([String].self, forKey: .sharedQuotaWith)
    }
}
struct PanelEvent: Identifiable, Decodable { var id: String; var time: Double; var kind: String; var message: String; var accountId: String? }
struct PanelWarning: Decodable { var field: String; var code: String; var message: String }
struct DiscoveredProfile: Decodable, Identifiable {
    var id: String, name: String, source: String
    var configDir: String?, email: String?
    var imported: Bool, hasStatusLine: Bool
}
struct PanelState: Decodable {
    var revision: Int, sequence: Int
    var serviceId: String
    var mode: String, activeAccount: String, preferredAccount: String
    var thresholdFiveHour: Int, thresholdSevenDay: Int, pollSeconds: Int, usageFreshSeconds: Int
    var switchCooldownSeconds: Int, hysteresisPoints: Int, maxFailoverAttempts: Int, maxConcurrentWakeups: Int
    var returnAfterReset: Bool, includeModelLimits: Bool
    var fallbackPolicy: String, unknownUsagePolicy: String
    var returnPolicy: String?
    var routingEnabled: Bool, routingBlocked: Bool, schedulingEnabled: Bool, restorePending: Bool
    var onboardingCompleted: Bool?, statusLineError: Bool?
    var onboardingStep: Int?
    var discoveredProfiles: [DiscoveredProfile]?
    var preferences: Preferences
    var accounts: [Account], events: [PanelEvent], warnings: [PanelWarning]
    var inflight: Int, observedSessions: Int
    var lastDecision: String
    var updatedAt: Double, refreshing: Bool
    var active: Account? { accounts.first { $0.id == activeAccount } }
}

final class PanelLayout: ObservableObject { @Published var size = PanelPlacement.preferredSize }

struct ResponseGate {
    private(set) var epoch = 0
    private var connection = ""
    private var sequence = -1
    mutating func connect(_ identity: String) -> Int {
        if connection != identity { connection = identity; epoch += 1; sequence = -1 }
        return epoch
    }
    mutating func accepts(sequence next: Int, epoch received: Int) -> Bool {
        guard received == epoch && next >= sequence else { return false }
        sequence = next; return true
    }
}

func dateLabel(_ seconds: Double, _ p: Preferences) -> String {
    Date(timeIntervalSince1970: seconds).formatted(.dateTime.locale(Locale(identifier: p.isChinese ? "zh_TW" : "en_US")).month(.abbreviated).day().hour().minute())
}

func ageLabel(_ timestamp: Double, _ p: Preferences) -> String {
    let age = max(0, Int(Date().timeIntervalSince1970 - timestamp))
    if age < 60 { return p.text("Updated \(age)s ago", "\(age) 秒前更新") }
    if age < 3600 { return p.text("Updated \(age / 60)m ago", "\(age / 60) 分鐘前更新") }
    return p.text("Updated \(age / 3600)h ago", "\(age / 3600) 小時前更新")
}

func statusLabel(_ value: String, _ p: Preferences) -> String {
    switch value {
    case "ready": return p.text("Ready", "可使用")
    case "login-required": return p.text("Sign in with official Claude Code", "請以官方 Claude Code 登入訂閱帳號")
    case "sync-paused", "sync-failed", "profile-verification-expired": return p.text("Login sync paused; choose Sync login to retry", "登入同步已暫停，請按「同步登入」重試")
    case "disabled": return p.text("Disabled", "已停用")
    case "query-cooldown": return p.text("Usage lookup cooling down", "用量查詢暫時限流")
    case "query-unavailable": return p.text("Usage lookup unavailable", "用量查詢暫時無法使用")
    case "provider-cooldown", "manual-provider-cooldown": return p.text("Provider cooldown", "模型服務暫停受理")
    case "awaiting-reset", "threshold-reached", "all-at-threshold": return p.text("Waiting for quota reset", "等待額度重設")
    case "usage-unknown", "usage-unavailable", "keep-current-usage-unknown": return p.text("Waiting for fresh usage", "等待新的用量資料")
    case "identity-changed", "identity-mismatch": return p.text("Review changed login", "請確認變更的登入身分")
    case "unknown", "starting", "sync-busy": return p.text("Synchronizing login", "正在同步登入")
    case "profile-unavailable", "profile-cooldown": return p.text("Identity lookup cooling down", "身分查詢等待重試")
    case "higher-priority-ready": return p.text("Returned to a higher available rank", "已回到較前的可用順位")
    case "preferred-ready": return p.text("Preferred account is ready", "優先帳號已可使用")
    case "login-syncing": return p.text("Confirming login after a restart", "重新啟動後確認登入中")
    case "automatic-failover": return p.text("Switched to available quota", "已切換到有額度的帳號")
    case "switch-cooldown": return p.text("Waiting for switch cooldown", "等待切換冷卻時間")
    case "manual": return p.text("Manually selected", "手動指定")
    case "success": return p.text("Wakeup completed", "喚醒已完成")
    case "failed": return p.text("Wakeup did not finish", "喚醒未完成")
    case "skipped-active-window": return p.text("Wakeup skipped; window already active", "已有使用時段，已略過喚醒")
    case "keep-current": return p.text("Current account is ready", "目前帳號可使用")
    case "no-enabled-accounts": return p.text("Add or enable an account", "請新增或啟用帳號")
    default: return p.text("Login needs attention", "登入需要處理")
    }
}
