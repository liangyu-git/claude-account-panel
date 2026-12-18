import AppKit
import SwiftUI

@main struct PopoverSurfaceTests {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        let controller = PopoverContentController(rootView: Color.clear)
        let surface = controller.view
        var checks = 0
        for appearance in [NSAppearance.Name.aqua, .darkAqua] {
            surface.appearance = NSAppearance(named: appearance)
            for size in [NSSize(width: 510, height: 664), NSSize(width: 510, height: 604), NSSize(width: 360, height: 480), NSSize(width: 640, height: 720)] {
                surface.setFrameSize(size)
                surface.layoutSubtreeIfNeeded()
                precondition(surface.isOpaque, "The popover background must not expose native chrome")
                precondition(controller.hosting.view.frame == surface.bounds, "Resizing must not leave an uncovered strip")
                guard let image = surface.bitmapImageRepForCachingDisplay(in: surface.bounds) else { fatalError("Missing surface bitmap") }
                surface.cacheDisplay(in: surface.bounds, to: image)
                for point in [(1, 1), (image.pixelsWide - 2, 1), (1, image.pixelsHigh - 2)] {
                    guard let color = image.colorAt(x: point.0, y: point.1) else { fatalError("Missing background sample") }
                    precondition(color.alphaComponent > 0.99, "The entire background must remain opaque")
                    checks += 1
                }
                checks += 2
            }
        }
        print("Popover surface: \(checks) frame/opacity assertions passed in light/dark appearance and repeated resizing.")
    }
}
