import Foundation

struct ChatMessage: Identifiable {
    enum Role: String { case system, user, assistant }
    let id = UUID()
    let role: Role
    var text: String
}

/// Anything that can answer. Swap FakeEngine for MLXEngine when the MLX package is added.
protocol LLMEngine {
    func generate(_ messages: [ChatMessage]) -> AsyncStream<String>
}

/// Proves the UI works before any model is installed.
struct FakeEngine: LLMEngine {
    func generate(_ messages: [ChatMessage]) -> AsyncStream<String> {
        AsyncStream { cont in
            Task {
                let reply = "This is the fake engine. UI works. Next: add the MLX package and MLXEngine (see SWIFT_PLAN.md Stage 3)."
                for w in reply.split(separator: " ") {
                    cont.yield(String(w) + " ")
                    try? await Task.sleep(nanoseconds: 40_000_000)
                }
                cont.finish()
            }
        }
    }
}

// TODO (Stage 3, step 4): implement with https://github.com/ml-explore/mlx-swift-examples (products MLXLLM, MLXLMCommon).
// Follow the package's CURRENT example for: load a model container (4-bit Qwen3 8B from mlx-community) and stream tokens.
// Ask the user before the first model download (about 5 GB).
//
// struct MLXEngine: LLMEngine {
//     func generate(_ messages: [ChatMessage]) -> AsyncStream<String> { ... }
// }
