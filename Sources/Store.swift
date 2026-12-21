import AppKit
import Foundation
import SwiftUI

final class PanelStore: ObservableObject {
    @Published var state: PanelState?
    @Published var online = false
    @Published var error: String?
    @Published var pending = Set<String>()
    var demo = false
    var rulesDraft: SettingsDraft<RuleDraft>?
    var onChange: (() -> Void)?
    let directory = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/ClaudeAccountPanel")
    let firstLaunch = !FileManager.default.fileExists(atPath: FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/ClaudeAccountPanel/config.json").path)
    private var timer: Timer?
    private var fetching = false
    private var starting = false
    private var responseGate = ResponseGate()
    private let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 10
        configuration.connectionProxyDictionary = [:]
        configuration.httpShouldSetCookies = false
        configuration.urlCache = nil
        return URLSession(configuration: configuration)
    }()
    var p: Preferences { state?.preferences ?? Preferences() }

    static var python: URL? {
        var candidates = ["/opt/homebrew/opt/python@3.13/bin/python3.13", "/usr/local/opt/python@3.13/bin/python3.13"]
        if let explicit = ProcessInfo.processInfo.environment["CLAUDE_PANEL_PYTHON"], explicit.hasPrefix("/") { candidates.insert(explicit, at: 0) }
        return candidates.first { FileManager.default.isExecutableFile(atPath: $0) }.map { URL(fileURLWithPath: $0) }
    }

    func helper(_ arguments: [String], completion: ((Bool) -> Void)? = nil) {
        if demo { completion?(true); return }
        guard let python = Self.python, let resources = Bundle.main.resourceURL else {
            error = p.text("Install the runtime with brew install python@3.13, then reopen the app.", "請先執行 brew install python@3.13 安裝執行環境，再重新開啟面板。")
            completion?(false); return
        }
        DispatchQueue.global(qos: .utility).async {
            let process = Process()
            process.executableURL = python
            process.arguments = [resources.appendingPathComponent("panelctl.py").path] + arguments
            process.standardInput = FileHandle.nullDevice; process.standardOutput = FileHandle.nullDevice; process.standardError = FileHandle.nullDevice
            var environment = ProcessInfo.processInfo.environment
            environment["PYTHONDONTWRITEBYTECODE"] = "1"; process.environment = environment
            var success = false
            do { try process.run(); process.waitUntilExit(); success = process.terminationStatus == 0 } catch {}
            DispatchQueue.main.async {
                if !success { self.error = self.p.text("The local helper could not finish. Check that official Claude Code is installed and inspect the private service log.", "本機輔助程式未完成。請確認已安裝官方 Claude Code，並查看私人服務紀錄。") }
                completion?(success)
            }
        }
    }

    func start() {
        guard !demo && !starting else { return }
        starting = true
        helper(["start", "--app-bundle", Bundle.main.bundlePath]) { _ in self.starting = false; self.refresh() }
        refresh()
        timer?.invalidate()
        timer = Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in self?.refresh() }
        timer?.tolerance = 0.5
    }

    func refresh() {
        guard !fetching && !demo else { return }
        fetching = true; request()
    }

    func request(_ action: [String: Any]? = nil, completion: ((Bool) -> Void)? = nil) {
        if demo { completion?(true); return }
        do {
            let connection = try JSONSerialization.jsonObject(with: Data(contentsOf: directory.appendingPathComponent("connection.json"))) as? [String: Any]
            guard let port = connection?["port"] as? Int, (1...65535).contains(port), let token = connection?["controlToken"] as? String,
                  let url = URL(string: "http://127.0.0.1:\(port)/" + (action == nil ? "state" : "action")) else { throw URLError(.cannotConnectToHost) }
            let epoch = responseGate.connect(connection?["serviceId"] as? String ?? "\(port):\(connection?["pid"] ?? "")")
            var query = URLRequest(url: url)
            query.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
            if let action {
                query.httpMethod = "POST"; query.setValue("application/json", forHTTPHeaderField: "Content-Type")
                query.httpBody = try JSONSerialization.data(withJSONObject: action)
            }
            session.dataTask(with: query) { data, response, failure in
                DispatchQueue.main.async {
                    defer { if action == nil { self.fetching = false }; self.onChange?() }
                    guard epoch == self.responseGate.epoch else {
                        if action != nil { self.error = self.p.text("The service restarted during this action. Reload saved settings before retrying; your draft was kept.", "操作期間服務已重啟。重試前請重新載入已儲存設定，目前輸入已保留。") }
                        completion?(false); return
                    }
                    guard let data, let response = response as? HTTPURLResponse, failure == nil else {
                        self.online = false
                        if action != nil { self.error = self.p.text("The local service could not be reached. Your draft was kept.", "無法連接本機服務，已保留目前輸入。") }
                        completion?(false); return
                    }
                    guard response.statusCode == 200 else {
                        let body = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
                        self.error = body?["error"] as? String ?? self.p.text("The action did not finish. Your draft was kept.", "操作未完成，已保留目前輸入。")
                        completion?(false); return
                    }
                    do {
                        let next = try JSONDecoder().decode(PanelState.self, from: data)
                        if self.responseGate.accepts(sequence: next.sequence, epoch: epoch) { self.state = next }
                        self.online = true; completion?(true)
                    } catch {
                        self.online = false
                        if action != nil { self.error = self.p.text("The service response could not be read. Your draft was kept.", "無法讀取服務回覆，已保留目前輸入。") }
                        completion?(false)
                    }
                }
            }.resume()
        } catch {
            if action == nil { fetching = false }; online = false; onChange?()
            if action != nil { self.error = p.text("Open the local service before saving. Your draft was kept.", "請先開啟本機服務，已保留目前輸入。") }
            completion?(false)
        }
    }

    func act(_ name: String, account: String? = nil, extra: [String: Any] = [:], completion: ((Bool) -> Void)? = nil) {
        let key = name + ":" + (account ?? "")
        guard !pending.contains(key) else { return }
        var action = extra
        action["action"] = name; action["ifRevision"] = state?.revision ?? 0
        if let account { action["accountId"] = account }
        pending.insert(key)
        request(action) { success in self.pending.remove(key); completion?(success) }
    }

    func save(_ settings: [String: Any], revision: Int, completion: @escaping (Bool) -> Void) {
        request(["action": "update-config", "settings": settings, "ifRevision": revision], completion: completion)
    }
}
