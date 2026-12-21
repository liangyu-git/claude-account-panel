import AppKit
import SwiftUI
import ScreenCaptureKit

func capturePopoverDiagnostics(_ window: NSWindow, to path: String) {
    func rect(_ value: NSRect) -> [Double] { [value.minX, value.minY, value.width, value.height] }
    func tree(_ view: NSView) -> [String: Any] {
        let safe = view.safeAreaInsets
        var data: [String: Any] = ["class": String(describing: type(of: view)), "frame": rect(view.frame), "bounds": rect(view.bounds),
                                  "safeArea": [safe.top, safe.left, safe.bottom, safe.right], "hidden": view.isHidden,
                                  "opaque": view.isOpaque, "children": view.subviews.map(tree)]
        if let effect = view as? NSVisualEffectView { data["material"] = effect.material.rawValue; data["blendingMode"] = effect.blendingMode.rawValue }
        return data
    }
    let value: [String: Any] = ["windowFrame": rect(window.frame), "contentLayoutRect": rect(window.contentLayoutRect),
                              "minimumSize": [window.minSize.width, window.minSize.height],
                              "content": window.contentView.map(tree) ?? [:]]
    if let bytes = try? JSONSerialization.data(withJSONObject: value, options: [.prettyPrinted, .sortedKeys]) { try? bytes.write(to: URL(fileURLWithPath: path)) }
}

@available(macOS 14.4, *)
func captureDemoWindow(_ window: NSWindow, to path: String, scale: Double, completion: (() -> Void)? = nil) {
    // The current-process API exposes only surfaces capturable without TCC consent.
    // No desktop, other application window, or real account data is captured.
    SCShareableContent.getCurrentProcessShareableContent { content, error in
        guard error == nil, let own = content?.windows.first(where: { $0.windowID == CGWindowID(window.windowNumber) }) else { fatalError("Own-window capture unavailable") }
        let configuration = SCStreamConfiguration()
        configuration.width = Int(window.frame.width * scale); configuration.height = Int(window.frame.height * scale)
        configuration.showsCursor = false; configuration.ignoreShadowsSingleWindow = true
        SCScreenshotManager.captureImage(contentFilter: SCContentFilter(desktopIndependentWindow: own), configuration: configuration) { image, failure in
            guard let image, failure == nil else { fatalError("Own-window rendering failed") }
            do { try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path)) }
            catch { fatalError("Cannot save own-window render") }
            print("Rendered actual synthetic SwiftUI window at \(Int(scale))x")
            DispatchQueue.main.async { if let completion { completion() } else { NSApp.terminate(nil) } }
        }
    }
}

extension Notification.Name { static let capDemoContinueGuide = Notification.Name("cap.demo.continue-guide") }

/// Synthetic-only evidence: finite entrance frames, then the production next action.
@available(macOS 14.4, *)
func captureGuideMotion(_ window: NSWindow, directory: String, scale: Double) {
    let root = URL(fileURLWithPath: directory, isDirectory: true)
    try! FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    var records: [[String: Any]] = []
    var phase = "entrance", index = 0
    var started = ProcessInfo.processInfo.systemUptime
    func frame() {
        let filename = "\(phase)-\(index).png"
        records.append(["file": filename, "phase": phase, "elapsedMS": Int((ProcessInfo.processInfo.systemUptime - started) * 1000)])
        captureDemoWindow(window, to: root.appendingPathComponent(filename).path, scale: scale) {
            index += 1
            if index < 4 { DispatchQueue.main.asyncAfter(deadline: .now() + 0.06) { frame() } }
            else if phase == "entrance" {
                phase = "next-step"; index = 0; started = ProcessInfo.processInfo.systemUptime
                NotificationCenter.default.post(name: .capDemoContinueGuide, object: nil)
                DispatchQueue.main.async { frame() }
            } else {
                let bytes = try! JSONSerialization.data(withJSONObject: records, options: [.prettyPrinted, .sortedKeys])
                try! bytes.write(to: root.appendingPathComponent("timing.json"))
                NSApp.terminate(nil)
            }
        }
    }
    DispatchQueue.main.async { frame() }
}

func demoArgument(_ name: String) -> String? {
    guard let i = CommandLine.arguments.firstIndex(of: name), CommandLine.arguments.count > i + 1 else { return nil }
    return CommandLine.arguments[i + 1]
}

func loadDemo(into store: PanelStore) {
    guard let resources = Bundle.main.resourceURL else { fatalError("Missing demo resources") }
    do {
        var value = try JSONSerialization.jsonObject(with: Data(contentsOf: resources.appendingPathComponent("demo-state.json"))) as! [String: Any]
        let now = Date().timeIntervalSince1970
        value["updatedAt"] = now
        var preferences = value["preferences"] as! [String: Any]
        preferences["language"] = demoArgument("--language") ?? "en"
        preferences["appearance"] = demoArgument("--appearance") ?? "dark"
        if CommandLine.arguments.contains("--reduced-motion") { preferences["reducedMotion"] = true }
        value["preferences"] = preferences
        var accounts = value["accounts"] as! [[String: Any]]
        for i in accounts.indices {
            accounts[i]["lastUsageAt"] = now - 40
            accounts[i]["nextFetchAt"] = now + 300
            var usage = accounts[i]["usage"] as! [String: [String: Any]]
            for key in Array(usage.keys) {
                usage[key]!["observedAt"] = now - 40
                usage[key]!["resetsAt"] = now + (key == "five_hour" ? 10800 : 3 * 86400)
            }
            accounts[i]["usage"] = usage
        }
        if CommandLine.arguments.contains("--empty") {
            accounts = []; value["activeAccount"] = ""; value["preferredAccount"] = ""; value["routingEnabled"] = false
            value["routingBlocked"] = true; value["lastDecision"] = "no-enabled-accounts"
        }
        if CommandLine.arguments.contains("--expired"), accounts.count > 1 { accounts[1]["authStatus"] = "login-required"; accounts[1]["routeStatus"] = "login-required" }
        if CommandLine.arguments.contains("--monitor-only") {
            for i in accounts.indices { accounts[i]["routeSessions"] = false }
            value["routingEnabled"] = false
        }
        if CommandLine.arguments.contains("--ranked-demo"), accounts.count == 2 {
            var third = accounts[1]
            third["id"] = "research"; third["name"] = "Research"; third["shortLabel"] = "LAB"
            third["priority"] = 2; third["configDir"] = "/tmp/claude-research"; third["email"] = "research@example.invalid"
            third["queryStatus"] = "current"; third["routeStatus"] = "ready"; third["usageError"] = NSNull()
            third["usage"] = ["five_hour": ["usedPercentage": 1, "resetsAt": now + 10800, "observedAt": now, "notStarted": false], "seven_day": ["usedPercentage": 4, "resetsAt": now + 86400, "observedAt": now, "notStarted": false]]
            accounts.append(third)
            for (index, key) in [(0, "five_hour"), (1, "seven_day")] {
                var usage = accounts[index]["usage"] as! [String: [String: Any]]
                usage[key]!["usedPercentage"] = 100; accounts[index]["usage"] = usage
                accounts[index]["routeStatus"] = "threshold-reached"; accounts[index]["queryStatus"] = "current"
            }
            value["activeAccount"] = "research"; value["returnPolicy"] = "priority"
            value["fallbackPolicy"] = "priority"; value["returnAfterReset"] = true
            value["lastDecision"] = "automatic-failover"
        }
        value["accounts"] = accounts
        value["discoveredProfiles"] = [["id": "saved-profile", "name": "claude-personal", "configDir": "/tmp/claude-personal", "email": "personal@example.invalid", "source": "current", "imported": false, "hasStatusLine": true]]
            + accounts.enumerated().map { index, a in ["id": "imported-\(index)", "name": a["name"] ?? "Personal", "configDir": a["configDir"] ?? NSNull(), "email": "saved@example.invalid", "source": "found", "imported": true, "hasStatusLine": index == 0] }
        if CommandLine.arguments.contains("--no-profiles") { value["discoveredProfiles"] = [] }
        store.state = try JSONDecoder().decode(PanelState.self, from: JSONSerialization.data(withJSONObject: value))
        if CommandLine.arguments.contains("--rules-draft"), let state = store.state {
            let editor = SettingsDraft(RuleDraft(state), revision: state.revision)
            editor.value.sevenDay = 100
            if CommandLine.arguments.contains("--rules-saving") { _ = editor.beginSave() }
            if CommandLine.arguments.contains("--rules-failed") { _ = editor.beginSave(); editor.complete(success: false) }
            store.rulesDraft = editor
        }
        store.demo = true; store.online = true
        if CommandLine.arguments.contains("--offline") { store.online = false }
    } catch { fatalError("Invalid synthetic demo resource") }
}

func renderDemo(to path: String) {
    let store = PanelStore(); loadDemo(into: store)
    let size = CGSize(width: Double(demoArgument("--width") ?? "500") ?? 500, height: Double(demoArgument("--height") ?? "720") ?? 720)
    let layout = PanelLayout(); layout.size = size
    NSApp.appearance = NSAppearance(named: store.p.appearance == "light" ? .aqua : .darkAqua)
    let tab = demoArgument("--tab") ?? "accounts"
    let content: AnyView
    if tab == "edit-profile" || tab == "edit-wakeup", let account = store.state?.accounts.first {
        content = AnyView(AccountEditor(store: store, account: account, initialPage: tab == "edit-wakeup" ? "wakeup" : "profile"))
    } else if tab == "add-account" { content = AnyView(AddAccountView(store: store)) }
    else { content = AnyView(PanelView(store: store, onClose: {}, tab: tab)) }
    let root = content.environmentObject(layout).environment(\.controlActiveState, .active)
    let hosting = NSHostingView(rootView: root)
    hosting.sizingOptions = []
    let window = NSWindow(contentRect: NSRect(origin: CGPoint(x: 100, y: 100), size: size), styleMask: [.borderless], backing: .buffered, defer: false)
    window.contentView = hosting
    window.orderFrontRegardless()
    window.makeKey()
    if let directory = demoArgument("--motion-frames"), #available(macOS 14.4, *) {
        captureGuideMotion(window, directory: directory, scale: Double(demoArgument("--scale") ?? "1") ?? 1)
        NSApp.run()
        return
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
        hosting.layoutSubtreeIfNeeded()
        let scale = Double(demoArgument("--scale") ?? "2") ?? 2
        if #available(macOS 14.4, *) { captureDemoWindow(window, to: path, scale: scale); return }
        guard let original = hosting.bitmapImageRepForCachingDisplay(in: hosting.bounds) else { fatalError("Cannot render SwiftUI") }
        hosting.cacheDisplay(in: hosting.bounds, to: original)
        let image = NSImage(size: size); image.addRepresentation(original)
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width * scale), pixelsHigh: Int(size.height * scale), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        bitmap.size = size
        NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        image.draw(in: NSRect(origin: .zero, size: size))
        NSGraphicsContext.restoreGraphicsState()
        do { try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: path)) }
        catch { fatalError("Cannot save SwiftUI render") }
        print("Rendered synthetic SwiftUI content at \(Int(scale))x")
        NSApp.terminate(nil)
    }
    NSApp.run()
}
