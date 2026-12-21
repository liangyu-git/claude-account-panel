import Foundation
import CoreGraphics

/// Screen coordinates may have negative origins or be vertically stacked.
enum PanelPlacement {
    static let preferredSize = CGSize(width: 510, height: 680)
    static let margin: CGFloat = 12
    static let contentPadding: CGFloat = 10
    static let chromeAllowance = CGSize(width: 24, height: 36)

    static func screenIndex(containing point: CGPoint, frames: [CGRect], fallback: Int?) -> Int? {
        if let match = frames.firstIndex(where: { $0.contains(point) }) { return match }
        if let fallback, frames.indices.contains(fallback) { return fallback }
        return frames.isEmpty ? nil : 0
    }

    static func contentSize(in visibleFrame: CGRect, preferred: CGSize = preferredSize) -> CGSize {
        // Reserve space for the native arrow/border as well as the menu bar and Dock.
        CGSize(width: min(preferred.width, max(1, visibleFrame.width - 2 * margin - chromeAllowance.width)),
               height: min(preferred.height, max(1, visibleFrame.height - 2 * margin - chromeAllowance.height)))
    }

    static func anchorPoint(in visibleFrame: CGRect, preferredX: CGFloat) -> CGPoint {
        CGPoint(x: min(max(preferredX, visibleFrame.minX + 1), visibleFrame.maxX - 1), y: visibleFrame.maxY)
    }

    static func clampedWindowFrame(_ frame: CGRect, in visibleFrame: CGRect) -> CGRect {
        let width = min(frame.width, visibleFrame.width)
        let height = min(frame.height, visibleFrame.height)
        return CGRect(x: min(max(frame.minX, visibleFrame.minX), visibleFrame.maxX - width),
                      y: min(max(frame.minY, visibleFrame.minY), visibleFrame.maxY - height),
                      width: width, height: height)
    }
}
