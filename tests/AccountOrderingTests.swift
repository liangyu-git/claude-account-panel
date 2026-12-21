import AppKit
import SwiftUI

@main struct AccountOrderingTests {
    static func main() throws {
        precondition(AccountOrdering.move(["one","two","three"], source:"three", target:"one") == ["three","one","two"])
        precondition(AccountOrdering.move(["one","two","three"], source:"one", target:"three") == ["two","three","one"])
        let session = AccountDrag(id:"three",nonce:UUID())
        let bytes = try JSONEncoder().encode(session)
        let provider = AccountOrdering.provider(session)
        precondition(provider.hasItemConformingToTypeIdentifier(AccountOrderEditor.dragType))
        let delivered = DispatchSemaphore(value: 0)
        var deliveredData: Data?
        provider.loadDataRepresentation(forTypeIdentifier: AccountOrderEditor.dragType) { data, _ in deliveredData = data; delivered.signal() }
        precondition(delivered.wait(timeout: .now() + 3) == .success, "The native drag provider must deliver its same-process payload")
        precondition(deliveredData.flatMap { try? JSONDecoder().decode(AccountDrag.self, from: $0) } == session)
        precondition(AccountOrdering.decodedDrop(bytes,session:session,target:"one",order:["one","two","three"]) == ["three","one","two"])
        precondition(AccountOrdering.decodedDrop(bytes,session:nil,target:"one",order:["one","two","three"]) == nil)
        precondition(AccountOrdering.decodedDrop(bytes,session:AccountDrag(id:"three",nonce:UUID()),target:"one",order:["one","two","three"]) == nil)
        precondition(AccountOrdering.decodedDrop(bytes,session:session,target:"deleted",order:["one","two","three"]) == nil)
        precondition(AccountOrdering.decodedDrop(Data("invalid".utf8),session:session,target:"one",order:["one","two","three"]) == nil)
        precondition(AccountOrdering.decodedDrop(Data(repeating:0,count:1025),session:session,target:"one",order:["one","two","three"]) == nil)
        var order = (0..<100).map { "account-\($0)" }
        let expected = Set(order)
        for index in 0..<1000 {
            order = AccountOrdering.move(order,source:order[index % order.count],target:order[(index * 17) % order.count])
            precondition(order.count == 100 && Set(order) == expected)
        }
        print("Account ordering: drag/keyboard moves, nonce validation, removed targets, oversized drops and 1,000 moves across 100 identities passed.")
    }
}
