import AppKit
import SwiftUI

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
        super.init(nibName: nil, bundle: nil)
    }
    required init?(coder: NSCoder) { fatalError("Use init(rootView:)") }
    override func loadView() {
        let surface = PopoverSurface()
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
