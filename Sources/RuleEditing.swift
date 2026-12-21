import SwiftUI

/// Owned by the store, so dismissing a transient popover does not discard edits.
final class SettingsDraft<Value: Equatable>: ObservableObject {
    @Published var value: Value {
        didSet { if value != oldValue { saved = false; failed = false } }
    }
    @Published private(set) var baseline: Value
    @Published private(set) var saving = false
    @Published private(set) var saved = false
    @Published private(set) var failed = false
    private(set) var revision: Int
    private var submitted: Value?
    var dirty: Bool { value != baseline }

    init(_ value: Value, revision: Int = 0) {
        self.value = value; baseline = value; self.revision = revision
    }
    func reload(_ value: Value, revision: Int = 0) {
        guard !saving else { return }
        self.value = value; baseline = value; self.revision = revision
        saved = false; failed = false
    }
    func synchronize(_ value: Value, revision: Int = 0) {
        guard !dirty, !saving, baseline != value || self.revision != revision else { return }
        reload(value, revision: revision)
    }
    func beginSave() -> (value: Value, revision: Int)? {
        guard dirty, !saving else { return nil }
        submitted = value; saving = true; saved = false; failed = false
        return (value, revision)
    }
    func complete(success: Bool, persisted: Value? = nil, revision: Int? = nil) {
        guard let submitted else { return }
        self.submitted = nil; saving = false
        guard success else { failed = true; return }
        baseline = persisted ?? submitted
        if value == submitted { value = baseline }
        if let revision { self.revision = revision }
        saved = !dirty; failed = false
    }
}

struct RulesSaveBar: View {
    @Environment(\.colorScheme) private var scheme
    let dirty: Bool, saving: Bool, saved: Bool, failed: Bool, online: Bool, chinese: Bool
    let effective: String
    let reload: () -> Void, save: () -> Void
    private func text(_ en: String, _ zh: String) -> String { chinese ? zh : en }
    private var status: String {
        if saving { return text("Saving…", "儲存中…") }
        if failed { return text("Save failed · draft kept", "儲存失敗，草稿已保留") }
        if !online { return text("Offline · draft kept", "離線，草稿已保留") }
        if dirty { return text("Changes not saved", "尚未儲存變更") }
        return saved ? text("Saved and applied", "已儲存並生效") : text("Rules are up to date", "目前規則已生效")
    }
    private var statusColor: Color {
        if failed { return .red }
        if dirty || !online { return scheme == .light ? Color(red: 0.60, green: 0.31, blue: 0.03) : .orange }
        return .secondary
    }
    var body: some View {
        VStack(spacing: 0) {
            Divider()
            VStack(alignment: .leading, spacing: 7) {
                HStack(spacing: 8) {
                    if saving { ProgressView().controlSize(.small) }
                    Label(status, systemImage: failed ? "exclamationmark.triangle" : dirty ? "circle.fill" : "checkmark.circle")
                        .font(.system(size: 11, weight: .semibold)).foregroundStyle(statusColor)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                    Button(text("Discard", "還原修改"), action: reload).disabled(!dirty || saving).fixedSize()
                    Button(text("Save & apply", "儲存並套用"), action: save)
                        .buttonStyle(.borderedProminent).disabled(!dirty || saving || !online).fixedSize()
                        .keyboardShortcut("s", modifiers: .command)
                        .help(text("Changes take effect only after saving. Command-S also saves.", "按下儲存後才會生效，也可以按 ⌘S。"))
                        .accessibilityIdentifier("rules-save")
                }
                Text(effective).font(.system(size: 11)).foregroundStyle(Color.secondary).fixedSize(horizontal: false, vertical: true)
            }.padding(.horizontal, 14).padding(.vertical, 12)
        }
    }
}
