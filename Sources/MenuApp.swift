import AppKit
import SwiftUI
import UserNotifications

final class MenuAnchorWindow: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSPopoverDelegate {
    let store = PanelStore(), layout = PanelLayout()
    private var statusItem: NSStatusItem!
    private let popover = NSPopover()
    private let geometry = PopoverGeometry()
    private var anchorWindow: MenuAnchorWindow!
    private var presentationScreen: NSScreen?
    private var observers: [NSObjectProtocol] = []
    private var seenEvents = Set<String>()
    private var receivedFirstState = false
    private var notificationsEnabled = false
    private var showedSetup = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        if CommandLine.arguments.contains("--demo") { loadDemo(into: store) }
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.target = self; statusItem.button?.action = #selector(toggle)
        statusItem.button?.image = NSImage(systemSymbolName: "person.2.circle", accessibilityDescription: "Claude Accounts")
        statusItem.button?.image?.isTemplate = true
        statusItem.button?.title = " Claude —"
        anchorWindow = MenuAnchorWindow(contentRect: NSRect(x: 0, y: 0, width: 2, height: 1), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        anchorWindow.isReleasedWhenClosed = false; anchorWindow.level = .statusBar
        anchorWindow.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary, .transient]
        anchorWindow.isOpaque = false; anchorWindow.backgroundColor = .clear; anchorWindow.hasShadow = false
        anchorWindow.ignoresMouseEvents = true; anchorWindow.isMovable = false
        anchorWindow.contentView = NSView(frame: NSRect(x: 0, y: 0, width: 2, height: 1))
        let hosting = PopoverContentController(rootView: PanelView(store: store, onClose: { [weak self] in self?.popover.performClose(nil) }, tab: store.demo ? demoArgument("--tab") ?? "accounts" : "accounts").environmentObject(layout))
        popover.hasFullSizeContent = true
        popover.contentViewController = hosting
        popover.behavior = .transient; popover.delegate = self
        if store.demo && demoArgument("--capture-popover") != nil { popover.behavior = .applicationDefined; popover.animates = false }
        observers.append(NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.popover.close() })
        observers.append(NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.activeSpaceDidChangeNotification, object: nil, queue: .main) { [weak self] _ in self?.popover.close() })
        store.onChange = { [weak self] in self?.update() }
        store.start(); update()
        if store.firstLaunch { showedSetup = true }
        if CommandLine.arguments.contains("--show") || store.demo || store.firstLaunch { DispatchQueue.main.async { self.show(followMouse: false) } }
    }
    private func screenID(_ screen: NSScreen?) -> NSNumber? { screen?.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber }
    private func targetScreen(followMouse: Bool) -> NSScreen? {
        if !followMouse, let focused = NSScreen.main { return focused }
        let screens = NSScreen.screens
        let fallback = screens.firstIndex { screenID($0) == screenID(NSScreen.main) }
        guard let index = PanelPlacement.screenIndex(containing: NSEvent.mouseLocation, frames: screens.map(\.frame), fallback: fallback) else { return nil }
        return screens[index]
    }
    private func usableFrame(_ screen: NSScreen) -> NSRect {
        var frame = screen.visibleFrame
        frame.size.height = max(1, min(frame.maxY, screen.frame.maxY - screen.safeAreaInsets.top) - frame.minY)
        return frame
    }
    @objc func toggle() {
        if popover.isShown, screenID(presentationScreen) == screenID(targetScreen(followMouse: true)) { popover.performClose(nil) }
        else { show(followMouse: true) }
    }
    func show(followMouse: Bool) {
        guard let screen = targetScreen(followMouse: followMouse), let anchor = anchorWindow.contentView else { return }
        if popover.isShown { popover.animates = false; popover.close() }
        let visible = usableFrame(screen)
        var x = followMouse ? NSEvent.mouseLocation.x : visible.maxX - 32
        if let button = statusItem.button, let window = button.window, screenID(window.screen) == screenID(screen) { x = window.convertToScreen(button.convert(button.bounds, to: nil)).midX }
        let point = PanelPlacement.anchorPoint(in: visible, preferredX: x)
        let preferred = CGSize(width: store.p.panelWidth, height: store.p.panelMaxHeight)
        let size = PanelPlacement.contentSize(in: visible, preferred: preferred)
        presentationScreen = screen; layout.size = size
        geometry.prepare(popover, size: size, visibleFrame: visible)
        anchorWindow.setFrame(NSRect(x: point.x - 1, y: point.y, width: 2, height: 1), display: false)
        anchorWindow.orderFrontRegardless()
        // The first window is placed before drawing; later opens retain native motion.
        popover.animates = geometry.hasPresented && !(store.p.reducedMotion || NSWorkspace.shared.accessibilityDisplayShouldReduceMotion)
        popover.show(relativeTo: anchor.bounds, of: anchor, preferredEdge: .minY)
        geometry.synchronize()
        popover.contentViewController?.view.window?.makeKey()
        store.refresh()
    }
    func popoverShouldDetach(_ popover: NSPopover) -> Bool { false }
    func popoverDidShow(_ notification: Notification) {
        geometry.synchronize()
        guard store.demo, let path = demoArgument("--capture-popover"), let window = popover.contentViewController?.view.window else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
            capturePopoverDiagnostics(window, to: path + ".json")
            guard let view = window.contentView, let bitmap = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { NSApp.terminate(nil); return }
            view.cacheDisplay(in: view.bounds, to: bitmap)
            if let bytes = bitmap.representation(using: .png, properties: [:]) { try? bytes.write(to: URL(fileURLWithPath: path)) }
            print("Rendered owned native popover content, including its full background surface")
            NSApp.terminate(nil)
        }
    }
    func popoverDidClose(_ notification: Notification) { if !popover.isShown { geometry.stopObserving(); anchorWindow.orderOut(nil) } }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { show(followMouse: false); return true }

    private func update() {
        let p = store.p
        NSApp.appearance = p.appearance == "light" ? NSAppearance(named: .aqua) : p.appearance == "dark" ? NSAppearance(named: .darkAqua) : nil
        guard let button = statusItem.button else { return }
        button.image = p.showStatusIcon ? NSImage(systemSymbolName: "person.2.circle", accessibilityDescription: "Claude Accounts") : nil
        button.image?.isTemplate = true
        guard let state = store.state, store.online else { button.title = " Claude —"; return }
        if state.onboardingCompleted == false && !showedSetup {
            showedSetup = true
            if !popover.isShown { DispatchQueue.main.async { self.show(followMouse: false) } }
        }
        var labels: [String] = []
        if let active = state.active {
            if p.statusLabel != "none" { labels.append(p.statusLabel == "name" ? String(active.config.name.prefix(16)) : active.config.shortLabel) }
            labels += p.statusMetrics.map { key in
                guard let w = active.usage[key] else { return "—" }
                return "\(Int((p.usageDisplay == "remaining" ? 100 - w.usedPercentage : w.usedPercentage).rounded()))%"
            }
            if p.showResetCountdown, let reset = active.usage["five_hour"]?.resetsAt {
                let minutes = max(0, Int((reset - Date().timeIntervalSince1970) / 60))
                labels.append(minutes >= 60 ? "\(minutes / 60)h\(minutes % 60)m" : "\(minutes)m")
            }
        }
        if state.mode == "manual" { labels.append("⏸") }
        if state.routingEnabled && state.routingBlocked { labels.append("!") }
        if labels.isEmpty && !p.showStatusIcon { labels = ["Claude"] }
        button.title = labels.isEmpty ? "" : " " + labels.joined(separator: " ")
        button.toolTip = "Claude Accounts · " + (state.active?.config.name ?? p.text("No account", "尚無帳號")) + "\n" + statusLabel(state.lastDecision, p)
        notify(state)
    }

    private func notify(_ state: PanelState) {
        guard !store.demo else { return }
        let enabled = state.preferences.notifications.values.contains(true)
        if receivedFirstState && enabled && !notificationsEnabled {
            UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { granted, _ in
                if !granted { DispatchQueue.main.async { self.store.error = self.store.p.text("Allow notifications for Claude Accounts in System Settings to receive alerts.", "請到系統設定允許 Claude Accounts 通知，才能收到提醒。") } }
            }
        }
        let fresh = receivedFirstState ? state.events.filter { !seenEvents.contains($0.id) } : []
        seenEvents = Set(state.events.map(\.id)); receivedFirstState = true; notificationsEnabled = enabled
        for event in fresh {
            let key = event.kind == "switch" ? "switch" : event.kind == "auth" ? "authFailure" : event.kind == "wakeup" && event.message == "failed" ? "wakeupFailure" : ""
            guard state.preferences.notifications[key] == true else { continue }
            let content = UNMutableNotificationContent(); content.title = "Claude Accounts"; content.body = statusLabel(event.message, state.preferences)
            UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: event.id, content: content, trigger: nil))
        }
    }
}
