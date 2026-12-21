import SwiftUI

@main struct SettingsDraftTests {
    private struct Rules: Equatable { var weekly: Int }
    static func main() {
        let editor = SettingsDraft(Rules(weekly: 90), revision: 1)
        precondition(!editor.dirty && editor.beginSave() == nil)
        editor.value.weekly = 100
        // A reopened view uses the store-owned session, not a fresh draft.
        let reopened = editor
        reopened.synchronize(Rules(weekly: 90), revision: 2)
        precondition(reopened.value.weekly == 100 && reopened.dirty && reopened.revision == 1)
        let first = editor.beginSave()!
        precondition(first.value.weekly == 100 && first.revision == 1)
        precondition(editor.beginSave() == nil, "Double clicks must not submit duplicate saves")
        editor.complete(success: false)
        precondition(editor.failed && editor.value.weekly == 100 && editor.baseline.weekly == 90)
        precondition(editor.revision == 1, "A conflict must retain the revision until explicit reload")
        editor.reload(Rules(weekly: 98), revision: 2)
        precondition(!editor.dirty && !editor.failed && editor.value.weekly == 98)
        editor.value.weekly = 100
        _ = editor.beginSave()
        editor.value.weekly = 99 // A later edit must survive a slower successful response.
        editor.complete(success: true, persisted: Rules(weekly: 100), revision: 3)
        precondition(editor.value.weekly == 99 && editor.baseline.weekly == 100 && editor.dirty && !editor.saved)
        let retry = editor.beginSave()!
        precondition(retry.value.weekly == 99 && retry.revision == 3)
        editor.complete(success: true, persisted: Rules(weekly: 99), revision: 4)
        precondition(editor.saved && !editor.dirty && !editor.saving && !editor.failed)
        editor.value.weekly = 100
        precondition(!editor.saved && editor.dirty, "Saved feedback must clear as soon as another edit is made")
        _ = editor.beginSave()
        editor.reload(Rules(weekly: 90), revision: 5)
        precondition(editor.value.weekly == 100, "Reload must not replace an in-flight submission")
        editor.complete(success: false)
        precondition(editor.dirty && editor.failed && editor.value.weekly == 100)
        print("Rule drafts: explicit apply, reopen retention, conflict/failure recovery, duplicate-save guard and in-flight edits passed.")
    }
}
