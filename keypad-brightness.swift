import Foundation
import IOKit.hid

// Talks HID++ 2.0 to the keypad over USB. Prints its brightness; an argument from 1 to 100 sets it first.
func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}
let reportID: UInt8 = 0x11, reportSize = 20, wired: UInt8 = 0xFF
let softwareID: UInt8 = 0x0D // Marks our replies: Logi Options+ shares the device.
let brightnessControl: [UInt8] = [0x80, 0x40]
var target: Int?
if CommandLine.arguments.count > 1 {
    guard let value = Int(CommandLine.arguments[1]), (1...100).contains(value) else { fail("Brightness must be an integer from 1 to 100") }
    target = value
}
let manager = IOHIDManagerCreate(kCFAllocatorDefault, IOOptionBits(kIOHIDOptionsTypeNone))
IOHIDManagerSetDeviceMatching(manager, [kIOHIDVendorIDKey: 0x046D, kIOHIDProductIDKey: 0xC354] as CFDictionary)
guard let device = (IOHIDManagerCopyDevices(manager) as? Set<IOHIDDevice>)?.first else { fail("MX Keypad is not connected") }
guard IOHIDDeviceOpen(device, IOOptionBits(kIOHIDOptionsTypeNone)) == kIOReturnSuccess else { fail("MX Keypad cannot be opened") }

var expected: [UInt8] = [], reply: [UInt8]?
let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 4096)
IOHIDDeviceRegisterInputReportCallback(device, buffer, 4096, { _, _, _, _, _, bytes, length in
    let report = Array(UnsafeBufferPointer(start: bytes, count: length))
    // An error reply carries 0xFF before the echoed feature and function.
    if report.count >= 7, report[1] == wired, Array(report[2...3]) == expected || (report[2] == 0xFF && Array(report[3...4]) == expected) { reply = report }
}, nil)
IOHIDDeviceScheduleWithRunLoop(device, CFRunLoopGetCurrent(), CFRunLoopMode.defaultMode.rawValue)
func call(_ feature: UInt8, _ function: UInt8, _ parameters: [UInt8] = []) -> [UInt8] {
    var report = [reportID, wired, feature, function << 4 | softwareID] + parameters
    report += [UInt8](repeating: 0, count: reportSize - report.count)
    expected = Array(report[2...3]); reply = nil
    guard IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, CFIndex(reportID), report, reportSize) == kIOReturnSuccess else { fail("MX Keypad rejected the request") }
    let deadline = Date().addingTimeInterval(1)
    while reply == nil, Date() < deadline { CFRunLoopRunInMode(.defaultMode, 0.05, true) }
    guard let answer = reply else { fail("MX Keypad did not answer") }
    guard answer[2] == feature else { fail("MX Keypad returned error \(answer[5])") }
    return Array(answer[4...])
}
let feature = call(0, 0, brightnessControl)[0]
guard feature != 0 else { fail("MX Keypad does not support brightness control") }
if let target { _ = call(feature, 2, [0, UInt8(target)]) }
let state = call(feature, 1)
print(Int(state[0]) << 8 | Int(state[1]))
