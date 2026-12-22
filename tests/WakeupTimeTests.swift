import Foundation

@main struct WakeupTimeTests {
    static func main() throws {
        let times = try WakeupTime.parse(" 9:00，０９：００\r\n 14 : 30；7:05、23:59", enabled: true, weekdays: [0])
        precondition(times == ["07:05", "09:00", "14:30", "23:59"])
        let disabled = try WakeupTime.parse("", enabled: false, weekdays: [])
        precondition(disabled.isEmpty)
        for input in ["24:00", "9:60", "9:0", "-9:00", "09:00 PM", "09::00"] {
            do {
                _ = try WakeupTime.parse(input, enabled: true, weekdays: [0])
                preconditionFailure("Invalid time was accepted: \(input)")
            } catch WakeupTime.InputError.invalidTime(let rejected) {
                precondition(rejected == input)
            }
        }
        do {
            _ = try WakeupTime.parse(" , \n", enabled: true, weekdays: [0])
            preconditionFailure("Enabled empty schedule was accepted")
        } catch WakeupTime.InputError.missingTime {}
        do {
            _ = try WakeupTime.parse("9:00", enabled: true, weekdays: [])
            preconditionFailure("Enabled schedule without a weekday was accepted")
        } catch WakeupTime.InputError.missingWeekday {}
        do {
            _ = try WakeupTime.parse(Array(repeating: "9:00", count: 25).joined(separator: ","), enabled: true, weekdays: [0])
            preconditionFailure("More than 24 time entries were accepted")
        } catch WakeupTime.InputError.tooManyTimes {}

        let instant = ISO8601DateFormatter().date(from: "2026-01-01T21:00:00Z")!
        let taipei = WakeupTime.zone("Asia/Taipei")!
        let losAngeles = WakeupTime.zone("America/Los_Angeles")!
        precondition(WakeupTime.resultTime(instant.timeIntervalSince1970, in: taipei) == "1/2 05:00")
        precondition(WakeupTime.resultTime(instant.timeIntervalSince1970, in: losAngeles) == "1/1 13:00")
        precondition(WakeupTime.zoneLabel("Asia/Taipei", chinese: true, at: instant) == "Asia/Taipei · UTC+08:00")
        precondition(WakeupTime.zoneLabel("Asia/Kathmandu", chinese: false, at: instant) == "Asia/Kathmandu · UTC+05:45")
        print("Wakeup time input and 24-hour timezone display passed.")
    }
}
