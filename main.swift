import AppKit

let application = NSApplication.shared
application.setActivationPolicy(.accessory)
if let index = CommandLine.arguments.firstIndex(of: "--render-demo"), CommandLine.arguments.count > index + 1 {
    renderDemo(to: CommandLine.arguments[index + 1])
} else {
    let delegate = AppDelegate()
    application.delegate = delegate
    application.run()
}
