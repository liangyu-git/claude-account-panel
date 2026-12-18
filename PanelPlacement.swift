import Foundation
import CoreGraphics

/// Screen coordinates may have negative origins or be vertically stacked.
enum PanelPlacement {
    static let preferredSize = CGSize(width: 510, height: 700)
    static let margin: CGFloat = 12

    static func screenIndex(containing point: CGPoint, frames: [CGRect], fallback: Int?) -> Int? {
        if let match = frames.firstIndex(where: { $0.contains(point) }) { return match }
        if let fallback, frames.indices.contains(fallback) { return fallback }
        return frames.isEmpty ? nil : 0
    }

    static func frame(in visibleFrame: CGRect, anchorX: CGFloat) -> CGRect {
        // Reduce the inset too on very small displays; never impose an offscreen minimum size.
        let inset = min(margin, max(0, min(visibleFrame.width, visibleFrame.height) / 4))
        let available = visibleFrame.insetBy(dx: inset, dy: inset)
        let size = CGSize(width: min(preferredSize.width, available.width),
                          height: min(preferredSize.height, available.height))
        let x = min(max(anchorX - size.width / 2, available.minX), available.maxX - size.width)
        return CGRect(x: x, y: available.maxY - size.height, width: size.width, height: size.height)
    }
}
