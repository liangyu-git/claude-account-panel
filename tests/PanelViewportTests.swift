import AppKit
import SwiftUI

/// Exercise the production view tree, including the long first-run guide.
@main struct PanelViewportTests {
    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
        let store = PanelStore()
        store.demo = true; store.online = true
        store.state = try JSONDecoder().decode(PanelState.self, from: data)
        let layout = PanelLayout()
        let controller = PopoverContentController(rootView: AnyView(EmptyView()))
        let geometry = PopoverGeometry(), popover = NSPopover()
        popover.contentViewController = controller; popover.hasFullSizeContent = true
        popover.behavior = .applicationDefined; popover.animates = false
        let anchor = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        anchor.contentView = NSView(frame: NSRect(x: 0, y: 0, width: 2, height: 1))
        anchor.isOpaque = false; anchor.backgroundColor = .clear
        var checks = 0
        for screen in NSScreen.screens {
            for tab in ["guide", "accounts", "preferences", "guide"] {
                for preferred in [NSSize(width: 500, height: 720), NSSize(width: 360, height: 480)] {
                    let visible = screen.visibleFrame
                    let size = PanelPlacement.contentSize(in: visible, preferred: preferred)
                    layout.size = size
                    controller.hosting.rootView = AnyView(PanelView(store: store, onClose: {}, tab: tab).environmentObject(layout))
                    geometry.prepare(popover, size: size, visibleFrame: visible)
                    anchor.setFrame(NSRect(x: visible.maxX - 24, y: visible.maxY, width: 2, height: 1), display: false)
                    anchor.orderFrontRegardless()
                    popover.show(relativeTo: anchor.contentView!.bounds, of: anchor.contentView!, preferredEdge: .minY)
                    geometry.synchronize()
                    RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
                    guard let window = controller.view.window else { fatalError("Missing panel window") }
                    precondition(window.frame.size == size, "\(tab): requested \(size), actual \(window.frame.size)")
                    precondition(controller.view.bounds.size == size && controller.hosting.view.bounds.size == size)
                    precondition(visible.insetBy(dx: -1, dy: -1).contains(window.frame))
                    precondition(controller.hosting.safeAreaRegions.isEmpty, "Native popover insets must not be added to the header")
                    checks += 4
                    geometry.stopObserving(); popover.close(); anchor.orderOut(nil)
                    RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.02))
                }
            }
        }
        print("Production panel: \(checks) guide/accounts/preferences viewport assertions passed on real displays.")
    }
}
