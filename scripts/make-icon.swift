import AppKit

let output = URL(fileURLWithPath: CommandLine.arguments[1])
let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".iconset")
try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
defer { try? FileManager.default.removeItem(at: directory) }
for (name, pixels) in [("icon_16x16",16),("icon_16x16@2x",32),("icon_32x32",32),("icon_32x32@2x",64),("icon_128x128",128),("icon_128x128@2x",256),("icon_256x256",256),("icon_256x256@2x",512),("icon_512x512",512),("icon_512x512@2x",1024)] {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pixels,pixelsHigh:pixels,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
    let scale = CGFloat(pixels)/1024
    let transform = NSAffineTransform(); transform.scale(by:scale); transform.concat()
    NSColor(calibratedRed: 0.09, green: 0.12, blue: 0.15, alpha: 1).setFill()
    NSBezierPath(roundedRect: NSRect(x: 30, y: 30, width: 964, height: 964), xRadius: 220, yRadius: 220).fill()
    for (x,y,tint) in [(CGFloat(240),CGFloat(570),NSColor(calibratedWhite:0.8,alpha:1)),(CGFloat(180),CGFloat(350),NSColor.systemOrange)] {
        tint.setFill(); NSBezierPath(roundedRect: NSRect(x:x,y:y,width:580,height:200),xRadius:55,yRadius:55).fill()
        NSColor(calibratedRed:0.09,green:0.12,blue:0.15,alpha:1).setFill()
        NSBezierPath(ovalIn:NSRect(x:x+45,y:y+65,width:70,height:70)).fill()
        NSBezierPath(roundedRect:NSRect(x:x+155,y:y+80,width:300,height:40),xRadius:20,yRadius:20).fill()
    }
    NSColor.systemMint.setFill(); NSBezierPath(ovalIn:NSRect(x:690,y:200,width:120,height:120)).fill()
    NSGraphicsContext.restoreGraphicsState()
    try bitmap.representation(using:.png,properties:[:])!.write(to:directory.appendingPathComponent(name+".png"))
}
let process = Process(); process.executableURL = URL(fileURLWithPath:"/usr/bin/iconutil")
process.arguments = ["-c","icns",directory.path,"-o",output.path]
try process.run(); process.waitUntilExit()
if process.terminationStatus != 0 { exit(1) }
