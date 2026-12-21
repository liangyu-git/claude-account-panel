import Foundation
import CoreGraphics

@main
struct PanelPlacementTests {
    static func main() {
        let primary = CGRect(x: 0, y: 0, width: 1512, height: 982)
        let left = CGRect(x: -1920, y: 50, width: 1920, height: 1080)
        let above = CGRect(x: 100, y: 982, width: 1920, height: 1080)
        let screens = [primary, left, above]
        precondition(PanelPlacement.screenIndex(containing: CGPoint(x: -100, y: 1100), frames: screens, fallback: 0) == 1, "A click on the left display must override the focused-screen fallback")
        precondition(PanelPlacement.screenIndex(containing: CGPoint(x: 500, y: 1800), frames: screens, fallback: 0) == 2, "Vertically stacked displays must use their actual global coordinates")
        precondition(PanelPlacement.screenIndex(containing: CGPoint(x: 1200, y: 950), frames: screens, fallback: 1) == 0, "A click on the focused display must not anchor to the other display")
        precondition(PanelPlacement.screenIndex(containing: CGPoint(x: -3000, y: -1000), frames: screens, fallback: 2) == 2, "A pointer in a display gap must fall back to the focused display")
        precondition(PanelPlacement.screenIndex(containing: .zero, frames: [], fallback: 0) == nil)

        let visibleFrames = [
            CGRect(x: 0, y: 70, width: 1512, height: 874),
            CGRect(x: -1920, y: 110, width: 1920, height: 982),
            CGRect(x: 100, y: 1042, width: 1920, height: 982),
            CGRect(x: 0, y: -900, width: 1280, height: 650),
            CGRect(x: -800, y: -500, width: 800, height: 480),
            CGRect(x: 100, y: 50, width: 390, height: 430),
        ]
        var checks = 5
        for visible in visibleFrames {
            for anchor in [visible.minX - 200, visible.minX + 8, visible.midX, visible.maxX - 8, visible.maxX + 200] {
                let size = PanelPlacement.contentSize(in: visible)
                let point = PanelPlacement.anchorPoint(in: visible, preferredX: anchor)
                precondition(size.width + PanelPlacement.chromeAllowance.width + 2 * PanelPlacement.margin <= visible.width, "Reserve room for native popover borders")
                precondition(size.height + PanelPlacement.chromeAllowance.height + 2 * PanelPlacement.margin <= visible.height, "Reserve room for the native arrow rather than clip content")
                precondition(size.width <= PanelPlacement.preferredSize.width && size.height <= PanelPlacement.preferredSize.height)
                precondition(point.x > visible.minX && point.x < visible.maxX && point.y == visible.maxY, "The menu anchor must remain on the selected display below the menu bar")
                precondition(size.width > 0 && size.height > 0)
                checks += 5
                for origin in [CGPoint(x: visible.minX - 300, y: visible.minY - 200), CGPoint(x: visible.maxX + 40, y: visible.maxY + 90), visible.origin] {
                    let frame = PanelPlacement.clampedWindowFrame(CGRect(origin: origin, size: size), in: visible)
                    precondition(visible.contains(frame), "Clamp the actual native window on displays with any origin")
                    precondition(frame.size == size, "A fitting popover keeps its requested size")
                    precondition(PanelPlacement.clampedWindowFrame(frame, in: visible) == frame, "Repeated settlement must be stable")
                    checks += 3
                }
            }
        }
        let short = PanelPlacement.contentSize(in: CGRect(x: 0, y: 0, width: 1280, height: 560))
        precondition(short.height == 500, "A short display must shrink the content and reserve native popover chrome")
        let tiny = CGRect(x: -20, y: -30, width: 50, height: 40)
        precondition(PanelPlacement.clampedWindowFrame(CGRect(x: 100, y: 100, width: 700, height: 800), in: tiny) == tiny)
        checks += 1
        print("Menu popover placement: \(checks + 1) assertions passed across horizontal, vertical, negative-origin, and short display layouts.")
    }
}
