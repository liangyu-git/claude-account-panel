import AppKit
import SwiftUI

/// Explicit breathing room for the native rounded clip, without inherited top insets.
struct PanelViewport: ViewModifier {
    let size: CGSize
    func body(content: Content) -> some View {
        content.padding(PanelPlacement.contentPadding)
            .frame(width: size.width, height: size.height, alignment: .top)
    }
}

/// AppKit owns the popover's clipped outline; one opaque surface fills its window.
final class PopoverSurface: NSView {
    override var isOpaque: Bool { true }
    override func draw(_ dirtyRect: NSRect) {
        NSColor.windowBackgroundColor.setFill()
        dirtyRect.fill()
    }
    override func viewDidChangeEffectiveAppearance() {
        super.viewDidChangeEffectiveAppearance()
        needsDisplay = true
    }
}

/// Keep SwiftUI's content-size updates from shrinking the popover's background.
final class PopoverContentController<Content: View>: NSViewController {
    let hosting: NSHostingController<Content>
    init(rootView: Content) {
        hosting = NSHostingController(rootView: rootView)
        hosting.sizingOptions = []
        // AppKit already clips the native arrow/corners. Inherited, changing
        // window safe areas must not become padding above the SwiftUI header.
        hosting.safeAreaRegions = []
        super.init(nibName: nil, bundle: nil)
    }
    required init?(coder: NSCoder) { fatalError("Use init(rootView:)") }
    override func loadView() {
        let surface = PopoverSurface()
        surface.autoresizingMask = [.width, .height]
        view = surface
        addChild(hosting)
        hosting.view.translatesAutoresizingMaskIntoConstraints = true
        hosting.view.autoresizingMask = [.width, .height]
        hosting.view.frame = surface.bounds
        surface.addSubview(hosting.view)
    }
    override func viewDidLayout() {
        super.viewDidLayout()
        if hosting.view.frame != view.bounds { hosting.view.frame = view.bounds }
    }
}

/// NSPopover can reuse its previous window size even after contentSize changes.
/// Synchronize the actual window, rather than only resizing its child view.
final class PopoverGeometry {
    private var size = NSSize.zero
    private var visibleFrame = NSRect.zero
    private weak var popover: NSPopover?
    private var resizeObserver: NSObjectProtocol?
    private var synchronizing = false
    private(set) var hasPresented = false

    func prepare(_ popover: NSPopover, size: NSSize, visibleFrame: NSRect) {
        stopObserving()
        self.popover = popover; self.size = size; self.visibleFrame = visibleFrame
        popover.contentViewController?.preferredContentSize = size
        popover.contentViewController?.view.setFrameSize(size)
        popover.contentViewController?.view.layoutSubtreeIfNeeded()
        popover.contentSize = size
    }

    func synchronize() {
        guard !synchronizing, let controller = popover?.contentViewController,
              let window = controller.view.window, size.width > 0, size.height > 0 else { return }
        synchronizing = true
        defer { synchronizing = false }
        // The content view itself may already have the requested size while the
        // reused native window still has its old frame (the original regression).
        if window.frame.size != size { window.setContentSize(size) }
        let frame = PanelPlacement.clampedWindowFrame(window.frame, in: visibleFrame)
        if window.frame != frame { window.setFrame(frame, display: false) }
        controller.view.setFrameSize(size)
        controller.view.layoutSubtreeIfNeeded()
        hasPresented = true
        if resizeObserver == nil {
            resizeObserver = NotificationCenter.default.addObserver(forName: NSWindow.didResizeNotification, object: window, queue: .main) { [weak self] _ in self?.synchronize() }
        }
    }

    func stopObserving() {
        if let resizeObserver { NotificationCenter.default.removeObserver(resizeObserver) }
        resizeObserver = nil
    }
    deinit { stopObserving() }
}
