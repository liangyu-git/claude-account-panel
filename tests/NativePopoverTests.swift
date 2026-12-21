import AppKit
import SwiftUI

@MainActor private final class ContentState: ObservableObject {
    @Published var loaded = false
    @Published var size = PanelPlacement.preferredSize
}

private struct HeaderMarker: NSViewRepresentable {
    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        view.identifier = NSUserInterfaceItemIdentifier("header-marker")
        return view
    }
    func updateNSView(_ nsView: NSView, context: Context) {}
}

private struct ChangingContent: View {
    @ObservedObject var state: ContentState
    var body: some View {
        VStack(spacing: 0) {
            HeaderMarker().frame(height: 8)
            if state.loaded {
                ScrollView { VStack { ForEach(0..<30) { Text("Synthetic account \($0)").padding() } } }
            } else { Text("Connecting").frame(maxHeight: .infinity) }
        }.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            .modifier(PanelViewport(size: state.size))
    }
}

@main struct NativePopoverTests {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let state = ContentState()
        let controller = PopoverContentController(rootView: ChangingContent(state: state))
        let popover = NSPopover()
        let geometry = PopoverGeometry()
        popover.hasFullSizeContent = true
        popover.contentViewController = controller
        popover.behavior = .applicationDefined
        popover.animates = false
        let anchor = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        anchor.isOpaque = false; anchor.backgroundColor = .clear
        anchor.contentView = NSView(frame: NSRect(x: 0, y: 0, width: 2, height: 1))
        var checks = 0
        func pump() { RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.04)) }
        for screen in NSScreen.screens {
            let visible = screen.visibleFrame
            for preferred in [CGSize(width: 500, height: 720), CGSize(width: 360, height: 480), CGSize(width: 640, height: 900)] {
                let size = PanelPlacement.contentSize(in: visible, preferred: preferred)
                for cycle in 0..<3 {
                    popover.animates = cycle > 0
                    state.loaded = cycle != 0
                    state.size = size
                    geometry.prepare(popover, size: size, visibleFrame: visible)
                    anchor.setFrame(NSRect(x: visible.maxX - 25, y: visible.maxY, width: 2, height: 1), display: false)
                    anchor.orderFrontRegardless()
                    popover.show(relativeTo: anchor.contentView!.bounds, of: anchor.contentView!, preferredEdge: .minY)
                    geometry.synchronize()
                    pump()
                    state.loaded.toggle()
                    pump()
                    guard let window = controller.view.window else { fatalError("Missing native popover window") }
                    precondition(window.frame.size == size, "The native window must use the current requested size, not a previous minimum")
                    let surfaceFrame = window.convertToScreen(controller.view.convert(controller.view.bounds, to: nil))
                    precondition(abs(surfaceFrame.height - window.frame.height) < 1, "Window \(window.frame) must match its surface \(surfaceFrame), including after data loads")
                    precondition(controller.hosting.view.frame == controller.view.bounds, "The host must fill the native surface")
                    precondition(visible.insetBy(dx: -1, dy: -1).contains(window.frame), "The first open must fit the selected display: \(window.frame), visible \(visible)")
                    func find(_ view: NSView) -> NSView? {
                        if view.identifier?.rawValue == "header-marker" { return view }
                        return view.subviews.lazy.compactMap { find($0) }.first
                    }
                    guard let header = find(controller.view) else { fatalError("Missing real header marker") }
                    let headerRect = controller.view.convert(header.bounds, from: header)
                    precondition(controller.view.bounds.maxY - headerRect.maxY <= 16, "The header must stay at the top, without a forehead")
                    precondition(controller.view.bounds.maxY - headerRect.maxY >= PanelPlacement.contentPadding - 1, "Content must clear the native rounded clip")
                    precondition(headerRect.minX >= PanelPlacement.contentPadding - 1 && headerRect.maxX <= controller.view.bounds.maxX - PanelPlacement.contentPadding + 1, "Rounded corners need horizontal breathing room too")
                    checks += 7
                    geometry.stopObserving()
                    popover.animates = false
                    popover.close()
                    anchor.orderOut(nil)
                    pump()
                }
            }
        }
        print("Native popover: \(checks) cold-open, data-load, reopen, header-origin and real-display assertions passed.")
    }
}
