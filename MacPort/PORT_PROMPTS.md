# Prompts for converting SuperAI Python tools to Swift (copy one, attach the .py file)

Common header (put before every prompt):
"You are a senior Swift/SwiftUI engineer. Target: macOS 15+, Swift 6, Apple Silicon, no third-party packages unless I say so.
Write complete, compiling code. Explain nothing; give files with their names. Keep behaviour identical to the Python original.
Do not invent APIs: if unsure, say which API you would check. After the code list exactly what I must click/add in Xcode."

A. Tool system + agent loop  (attach core/agent.py, tools/registry.py)
"Port the tool registry and the agent loop to Swift: protocol Tool, ToolRegistry, a JSON tool-call parser, and the loop that calls
an `LLMEngine` (protocol, I give streaming `generate(messages) -> AsyncStream<String>`), runs tools, feeds results back, max steps."

B. Long memory  (attach core/longmem.py)
"Port to Swift using SQLite FTS5 via the system sqlite3 library. Same tables, sync() from history, recall(query, budgetTokens)."

C. web_studio / web_design  (attach tools/web_studio.py, web_design.py)
"Port the site generator to Swift: spec as Codable structs (keep spec.json compatible), the HTML/CSS/JS renderers per section type,
check_site, build_site writing the folder + zip. Keep the grounding sanitizer rules."

D. site_editor  (attach tools/site_editor.py)
"Option 1: keep the editor UI (HTML/JS string) and serve it with a tiny local HTTP server in Swift (Network framework) bound to
127.0.0.1 with a token. Port the API routes. Option 2: tell me how to run the Python file as a helper process instead."

E. design_studio  (attach tools/design_studio.py)
"Port logo marks, poster/card/brandkit SVG generation to Swift; PNG export with NSImage/WebKit."

F. model3d  (attach tools/model3d.py)
"Port primitives, STL/OBJ/GLB writers to Swift; preview with SceneKit (SCNScene) in a SwiftUI view."

G. music_gen (procedural part only)  (attach tools/music_gen.py)
"Port the numpy synthesis to Swift with Accelerate/AVFoundation; STYLES presets; write wav/m4a; progress callback. Drop ACE-Step."

H. scene_video  (attach tools/scene_video.py)
"Port make_video to AVFoundation (AVAssetWriter): Ken-Burns camera move, particles, haze, vignette, music mix."

I. Chat UI polish
"SwiftUI chat window: sidebar of chats, streaming text, stop button, tool-progress status line, settings (model, memory),
drag-and-drop files, dark mode."
