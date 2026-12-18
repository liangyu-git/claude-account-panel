import Foundation

@main struct StateContractTests {
    static func main() throws {
        let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
        let states = try JSONDecoder().decode([PanelState].self, from: data)
        precondition(states.count >= 4)
        precondition(states[0].accounts.isEmpty && states[0].routingBlocked)
        precondition(states[0].onboardingCompleted == false && states[0].onboardingStep == 0)
        precondition(states[1].accounts.count == 3)
        precondition(states[1].preferences.activeHighlight == "orange")
        precondition(states[2].mode == "manual")
        precondition(states[3].accounts.contains { $0.authStatus == "identity-changed" && $0.pendingPrincipal != nil })
        for state in states {
            for account in state.accounts {
                let value = account.config.payload
                precondition(value["configDir"] != nil)
                precondition(value["thresholdFiveHour"] != nil)
                precondition(value["thresholdSevenDay"] != nil)
                precondition(value["routeSessions"] as? Bool != nil)
                precondition(value["statusLineEnabled"] as? Bool != nil)
            }
        }
        var gate = ResponseGate()
        let previous = gate.connect("previous-service")
        precondition(gate.accepts(sequence: 100, epoch: previous))
        precondition(!gate.accepts(sequence: 99, epoch: previous))
        let current = gate.connect("restarted-service")
        precondition(gate.accepts(sequence: 1, epoch: current))
        precondition(!gate.accepts(sequence: 101, epoch: previous), "A late response from an old process must not overwrite the new active account")
        print("SwiftUI/backend state contract: empty, ready, pinned and changed-identity states decoded; nullable settings survive encoding.")
    }
}
