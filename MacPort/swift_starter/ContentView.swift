import SwiftUI

@main
struct SuperAIMacApp: App {
    var body: some Scene {
        WindowGroup("SuperAI") { ContentView().frame(minWidth: 640, minHeight: 480) }
    }
}

@MainActor
final class ChatModel: ObservableObject {
    @Published var messages: [ChatMessage] = [
        ChatMessage(role: .system, text: "You are SuperAI, Rehan's local assistant. Be concise. Never invent facts.")
    ]
    @Published var busy = false
    var engine: LLMEngine = FakeEngine()
    private var task: Task<Void, Never>?

    func send(_ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty, !busy else { return }
        messages.append(ChatMessage(role: .user, text: t))
        messages.append(ChatMessage(role: .assistant, text: ""))
        busy = true
        let history = Array(messages.dropLast())
        task = Task {
            for await piece in engine.generate(history) {
                if Task.isCancelled { break }
                messages[messages.count - 1].text += piece
            }
            busy = false
        }
    }
    func stop() { task?.cancel(); busy = false }
}

struct ContentView: View {
    @StateObject private var chat = ChatModel()
    @State private var input = ""

    var body: some View {
        VStack(spacing: 0) {
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        ForEach(chat.messages.filter { $0.role != .system }) { m in
                            Text(m.text.isEmpty ? "…" : m.text)
                                .textSelection(.enabled)
                                .padding(10)
                                .frame(maxWidth: .infinity, alignment: m.role == .user ? .trailing : .leading)
                                .background(m.role == .user ? Color.accentColor.opacity(0.18) : Color.gray.opacity(0.14))
                                .clipShape(RoundedRectangle(cornerRadius: 10))
                                .id(m.id)
                        }
                    }.padding()
                }
                .onChange(of: chat.messages.last?.text) { _, _ in
                    if let id = chat.messages.last?.id { proxy.scrollTo(id, anchor: .bottom) }
                }
            }
            Divider()
            HStack {
                TextField("Ask SuperAI…", text: $input).textFieldStyle(.roundedBorder).onSubmit(go)
                if chat.busy { Button("Stop") { chat.stop() } } else { Button("Send", action: go) }
            }.padding()
        }
    }
    private func go() { chat.send(input); input = "" }
}
