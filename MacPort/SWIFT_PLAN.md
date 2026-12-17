# SuperAI in Swift for Mac - Complete Plan

Goal: the same SuperAI (chat + tools + website/design/3D/music + memory) as a native Mac app in Swift, with the
AI model running INSIDE the app (no Ollama, no LM Studio).

Reality check first
- The Mac Air (16 GB, shared memory) is slower than the RTX laptop. Use an 8B model (4-bit, about 5 GB). 14B is tight.
- AI video (LTX) and the forex bot (MT5) do NOT come to the Mac. Image AI (SDXL) is possible but slow: later, optional.
- A local 8B/14B model is NOT good enough to convert a big Python program to Swift reliably. Use Claude (Xcode's AI
  assistant or claude.ai) for the conversion; the local model is for SuperAI's daily chat.
- Nothing here was tested on a real Mac. Package names/APIs change: when a step fails, give the exact error to Claude.

## Stage 0 - On Windows (10 min)
1. Double-click copy_to_usb.bat, pick the USB letter. This copies D:\SuperAI source code (small) to the USB.
2. Optional: copy D:\SuperAI\data\history.db (your chat memory).

## Stage 1 - Mac setup (30-60 min, mostly downloading)
1. Copy SuperAI_source and MacPort from the USB to the Mac (Documents/SuperAI).
2. Terminal: bash MacPort/mac_step1_setup.sh   (it tells what is missing)
3. Install Xcode (App Store, free, ~10+ GB). Open it once and accept the licence.
4. Keep 40+ GB free: Xcode + model files.

## Stage 2 - Safety net: Python SuperAI on the Mac (optional but recommended, 1-2 h)
Purpose: have a working SuperAI on the Mac while Swift is being built.
- pip install PySide6 numpy scipy pillow ...(what requirements say); replace Windows-only calls (os.startfile -> `open`).
- Local AI: LM Studio (easy) or mlx-lm. Point config local_model to it.
- Website/design/3D tools should work as they are. Music: procedural presets work; ACE-Step is a GPU job - skip.

## Stage 3 - Swift app skeleton (1 day)
1. Xcode -> New Project -> macOS -> App (SwiftUI) -> name SuperAIMac.
2. Replace the generated files with swift_starter/ContentView.swift and swift_starter/LLMEngine.swift.
3. Run (Cmd+R). A chat window opens with a fake engine - proves the UI works.
4. Add the model engine (the part that needs current docs):
   File -> Add Package Dependencies -> https://github.com/ml-explore/mlx-swift-examples
   Add products MLXLLM and MLXLMCommon. In LLMEngine.swift implement `MLXEngine` (marked TODO) using the package's
   current "load model container + generate" example. Model: a 4-bit Qwen3 8B from the mlx-community on Hugging Face
   (downloaded on first run - ask Rehan before downloading, ~5 GB).
5. Streaming text into the chat view, stop button, system prompt = the rules in core/agent.py (convert them to a Swift string).

## Stage 4 - Tool system in Swift (2-4 days)
Swift version of tools/registry.py: a `Tool` protocol { name, description, parameters, run(args) async -> String }
and a `ToolRegistry`. The model answers with a JSON tool call, the app runs the tool, feeds the result back
(same loop as core/agent.py _run_llm). Use PORT_PROMPTS.md prompt "A" for this.

## Stage 5 - Port the tools in this order (each 0.5-2 days; one per session; test each)
1. Files/notes/memory (SQLite FTS5 - Swift can use the built-in sqlite3 or GRDB) - core/longmem.py
2. web_studio + web_design + site_editor  (mostly text/HTML generation; the editor server -> tiny local web server,
   or simply keep running the Python editor as a helper process)
3. design_studio (SVG logos/posters - SVG generation ports easily; PNG export via AppKit/WebKit)
4. model3d (STL/OBJ/GLB writers - pure maths, ports easily; preview via SceneKit - Mac has it built in)
5. music_gen (procedural synth - AVFoundation / Accelerate; ACE-Step dropped)
6. make_video (scene video) - AVFoundation; AI video - dropped
7. Gmail/Calendar/etc. connectors - last, they need OAuth rework
Tip: tools that are hard to port can stay Python and be started by the Swift app as a helper (Process) - mixed is OK.

## Stage 6 - Polish and ship for yourself (1-2 days)
App icon, menu bar, settings window, "model download" screen with progress, crash log to ~/Library/Logs,
Product -> Archive -> export a .app (personal use needs no paid account; running on other Macs needs signing).

## Rough time (with Claude writing the code, you testing)
Stage 2: 1-2 h | Stage 3: 1 day | Stage 4: 2-4 days | Stage 5: 2-3 weeks | Stage 6: 1-2 days.

## How to work each step with SuperAI/Claude
- Open PORT_PROMPTS.md, copy ONE prompt, attach the Python file, run it in Claude (Xcode assistant or claude.ai).
- Paste the Swift result into Xcode, press Cmd+B. Copy any compiler error back to Claude. Repeat until it builds.
- Commit working steps (Xcode: Source Control -> Commit) so you can go back.

## Decision points
- If the Swift port feels too heavy after Stage 3: stay on Stage 2 (Python on Mac). Both are fine.
- If the Air is too slow: keep the RTX laptop as the main SuperAI machine.
