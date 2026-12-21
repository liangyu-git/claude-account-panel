import AppKit
import SwiftUI

struct RankedAccount: Identifiable { let id: String, name: String; let enabled: Bool }
struct AccountDrag: Codable, Equatable { let id: String; let nonce: UUID }

enum AccountOrdering {
    static func provider(_ session: AccountDrag) -> NSItemProvider {
        let data = (try? JSONEncoder().encode(session)) ?? Data()
        let provider = NSItemProvider()
        provider.registerDataRepresentation(forTypeIdentifier: AccountOrderEditor.dragType, visibility: .ownProcess) { callback in callback(data, nil); return nil }
        return provider
    }
    static func move(_ order: [String], source: String, target: String) -> [String] {
        guard Set(order).count == order.count, let from = order.firstIndex(of: source),
              let to = order.firstIndex(of: target), from != to else { return order }
        var result = order; result.remove(at: from); result.insert(source, at: to)
        return result
    }
    static func decodedDrop(_ data: Data, session: AccountDrag?, target: String, order: [String]) -> [String]? {
        guard data.count <= 1024, let session, let payload = try? JSONDecoder().decode(AccountDrag.self, from: data),
              payload == session, order.contains(payload.id), order.contains(target) else { return nil }
        return move(order, source: payload.id, target: target)
    }
}

struct AccountOrderEditor: View {
    static let dragType = "io.github.liangyu-git.claude-account-panel.account-rank"
    let accounts: [RankedAccount]
    @Binding var order: [String]
    let chinese: Bool, reducedMotion: Bool
    @Environment(\.accessibilityReduceMotion) private var systemReduceMotion
    @State private var dragging: AccountDrag?
    @State private var hovered: String?
    private func text(_ en: String, _ zh: String) -> String { chinese ? zh : en }
    private var rows: [String] {
        let known = Set(accounts.map(\.id))
        return order.filter { known.contains($0) } + accounts.map(\.id).filter { !order.contains($0) }
    }
    private func move(_ identity: String, by delta: Int) {
        let current = rows
        guard let index = current.firstIndex(of: identity), current.indices.contains(index + delta) else { return }
        order = AccountOrdering.move(current, source: identity, target: current[index + delta])
    }
    var body: some View {
        VStack(spacing: 6) {
            ForEach(Array(rows.enumerated()), id: \.element) { index, identity in
                if let account = accounts.first(where: { $0.id == identity }) {
                    HStack(spacing: 10) {
                        Text("\(index + 1)").font(.system(size: 12, weight: .bold, design: .rounded)).monospacedDigit()
                            .frame(width: 24, height: 24).background(Color.primary.opacity(0.07), in: Circle())
                        Image(systemName: "line.3.horizontal").font(.system(size: 12)).foregroundStyle(Color.secondary).accessibilityHidden(true)
                        Text(account.name).font(.system(size: 12, weight: .medium)).lineLimit(1).help(account.name)
                        Spacer(minLength: 0)
                        if !account.enabled { Text(text("Disabled", "已停用")).font(.system(size: 10)).foregroundStyle(Color.secondary) }
                        Menu {
                            Button(text("Move up", "往上移")) { move(identity, by: -1) }.disabled(index == 0)
                            Button(text("Move down", "往下移")) { move(identity, by: 1) }.disabled(index == rows.count - 1)
                        } label: { Image(systemName: "ellipsis") }.menuStyle(.borderlessButton).fixedSize()
                            .accessibilityLabel(text("Reorder \(account.name)", "調整 \(account.name) 順位"))
                            .help(text("Move this account up or down", "往上或往下移動此帳號"))
                    }.padding(.horizontal, 10).padding(.vertical, 8)
                        .background(Color.primary.opacity(hovered == identity ? 0.10 : 0.035), in: RoundedRectangle(cornerRadius: 9))
                        .overlay(RoundedRectangle(cornerRadius: 9).stroke(Color.primary.opacity(hovered == identity ? 0.35 : 0.07)))
                        .contentShape(Rectangle())
                        .onDrag {
                            let session = AccountDrag(id: identity, nonce: UUID()); dragging = session
                            return AccountOrdering.provider(session)
                        }
                        .onDrop(of: [Self.dragType], delegate: RankDrop(target: identity, order: $order, dragging: $dragging, hovered: $hovered))
                        .accessibilityElement(children: .contain)
                        .accessibilityLabel(text("Rank \(index + 1), \(account.name)", "第 \(index + 1) 順位，\(account.name)"))
                }
            }
            if rows.isEmpty { Text(text("Add an account to set its rank.", "新增帳號後即可設定順位。")).font(.callout).foregroundStyle(Color.secondary) }
        }.animation(reducedMotion || systemReduceMotion ? nil : .easeInOut(duration: 0.15), value: order)
            .onDisappear { dragging = nil; hovered = nil }
    }
}

private struct RankDrop: DropDelegate {
    let target: String
    @Binding var order: [String]
    @Binding var dragging: AccountDrag?
    @Binding var hovered: String?
    func validateDrop(info: DropInfo) -> Bool { dragging != nil && info.hasItemsConforming(to: [AccountOrderEditor.dragType]) }
    func dropEntered(info: DropInfo) { if validateDrop(info: info) { hovered = target } }
    func dropExited(info: DropInfo) { if hovered == target { hovered = nil } }
    func dropUpdated(info: DropInfo) -> DropProposal? { DropProposal(operation: validateDrop(info: info) ? .move : .cancel) }
    func performDrop(info: DropInfo) -> Bool {
        guard validateDrop(info: info), let session = dragging, let provider = info.itemProviders(for: [AccountOrderEditor.dragType]).first else { return false }
        provider.loadDataRepresentation(forTypeIdentifier: AccountOrderEditor.dragType) { data, _ in
            DispatchQueue.main.async {
                guard dragging == session else { return }
                if let data, let result = AccountOrdering.decodedDrop(data, session: dragging, target: target, order: order) { order = result }
                dragging = nil; hovered = nil
            }
        }
        return true
    }
}
