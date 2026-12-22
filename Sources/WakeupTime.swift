import Foundation

enum WakeupTime {
    enum InputError: Error {
        case invalidTime(String), tooManyTimes, missingTime, missingWeekday

        func message(chinese: Bool) -> String {
            switch self {
            case .invalidTime(let value):
                return chinese ? "「\(value)」不是有效時間。請輸入 9:00 或 14:30。" : "“\(value)” is invalid. Enter a 24-hour time such as 9:00 or 14:30."
            case .tooManyTimes:
                return chinese ? "最多可輸入 24 個喚醒時間。" : "Enter up to 24 wakeup times."
            case .missingTime:
                return chinese ? "啟用排程前，請至少輸入一個時間。" : "Enter at least one time for an enabled schedule."
            case .missingWeekday:
                return chinese ? "啟用排程前，請至少選一天。" : "Select at least one day for an enabled schedule."
            }
        }
    }

    static func parse(_ input: String, enabled: Bool, weekdays: [Int]) throws -> [String] {
        let entries = input.split { $0.isNewline || ",，、;；".contains($0) }
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        guard entries.count <= 24 else { throw InputError.tooManyTimes }
        var times = Set<String>()
        for entry in entries {
            let narrow = entry.applyingTransform(.fullwidthToHalfwidth, reverse: false) ?? entry
            let fields = narrow.split(separator: ":", omittingEmptySubsequences: false)
                .map { $0.trimmingCharacters(in: .whitespaces) }
            guard fields.count == 2, (1...2).contains(fields[0].count), fields[1].count == 2,
                  fields.allSatisfy({ $0.utf8.allSatisfy { (48...57).contains($0) } }),
                  let hour = Int(fields[0]), (0...23).contains(hour),
                  let minute = Int(fields[1]), (0...59).contains(minute) else {
                throw InputError.invalidTime(String(entry.prefix(24)))
            }
            times.insert(String(format: "%02d:%02d", hour, minute))
        }
        if enabled && times.isEmpty { throw InputError.missingTime }
        if enabled && weekdays.isEmpty { throw InputError.missingWeekday }
        return times.sorted()
    }

    static func zone(_ setting: String) -> TimeZone? {
        setting == "local" ? .autoupdatingCurrent : TimeZone(identifier: setting)
    }

    static func zoneLabel(_ setting: String, chinese: Bool, at date: Date = .now) -> String? {
        guard let zone = zone(setting) else { return nil }
        let label = setting == "local" ? (chinese ? "電腦本地時間" : "Mac local time") : setting
        let offset = zone.secondsFromGMT(for: date)
        let hours = abs(offset) / 3600
        let minutes = (abs(offset) % 3600) / 60
        return label + " · UTC\(offset < 0 ? "−" : "+")" + String(format: "%02d:%02d", hours, minutes)
    }

    static func resultTime(_ timestamp: Double, in timeZone: TimeZone) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.timeZone = timeZone
        formatter.dateFormat = "M/d HH:mm"
        return formatter.string(from: Date(timeIntervalSince1970: timestamp))
    }
}
