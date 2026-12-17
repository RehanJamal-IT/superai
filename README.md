# ⚡ SuperAI — your own local super AI (Windows)

Made by **Rehan Jamal** — IT Manager, Dubai · 📧 rehanjamal88@gmail.com · [About me](ABOUT-ME.md)

A local AI assistant I built for my daily work as an IT Manager (450+ users): it answers and acts on the PC,
runs an **IT help desk with e-mail tickets**, tracks **laptops and other assets**, monitors the network,
helps with remote support, Microsoft 365 / Intune, and follows the markets. The AI brain runs on my own GPU.

## Screenshots
*(demo data — names and tickets below are examples, not real company data)*

| IT Help Desk — tickets with priority and SLA | Ticket board (drag & drop) |
|---|---|
| ![Help desk](docs/images/helpdesk.png) | ![Ticket board](docs/images/ticket-board.png) |
| **Asset inventory — laptops, desktops, printers** | **Chat — SuperAI uses its tools (example conversation)** |
| ![Inventory](docs/images/inventory.png) | ![Chat](docs/images/chat.png) |

## Built with
Python · PySide6 (Qt) · SQLite · Ollama (local LLMs: Qwen) · Whisper (speech) · Outlook / Microsoft Graph ·
MetaTrader 5 · PyInstaller / Inno Setup — designed and built by me together with AI coding assistants.

Built for: Intel Core Ultra 9 • 64 GB RAM • RTX 5070 Ti (16 GB) • everything stored in `D:\SuperAI`

## What it can do
| Power | How |
|---|---|
| 🧠 Think and plan | A local model runs on your GPU with Ollama (`qwen3:14b`, and `gpt-oss:20b` if you download it). In **auto** mode it calls Claude / ChatGPT / Gemini **only when a task is too hard**, through your API key. |
| 📁 Your files (D:) | Reads, writes, searches, copies and moves files, and makes Word documents. It reads PDF, DOCX, XLSX, PPTX and code. It can only touch the folders you allow in Settings. Deleted files go to the Recycle Bin. |
| 📊 Very large data (20 GB+) | DuckDB queries CSV, Excel, Parquet and JSON files of any size with SQL, without loading them fully into RAM, and can draw charts. |
| 🌐 Internet | Searches the web, reads pages and online PDFs, downloads files, and opens links in your browser. |
| 🖱 Your computer | Takes screenshots, clicks, double-clicks, drags, scrolls, types (any language), presses shortcuts, opens apps and manages windows. |
| 👁 RJ Vision (your own module) | Finds things on screen in 4 ways: 1) OCR, 2) Windows UI Automation, 3) numbered boxes checked by the Qwen3-VL vision model, 4) pointing plus zoom. Everything runs locally. |
| ⏺ Screen recording | Saves MP4 videos to `D:\SuperAI\recordings`. |
| 💾 Memory | A SQLite database on D:. Saves facts, research, chats and indexed documents. Search uses full-text search plus GPU embeddings. |
| 📚 Learn | "Learn about X" makes it read several websites, write notes and save them permanently. |
| 🔐 Permission | Installing or uninstalling apps **always** asks you. Deleting files and running commands ask you by default. You can change all of this in Settings → Permissions. |
| 🛑 Emergency stop | **Stop** button, **Esc**, **Ctrl+Alt+X** from anywhere, or move the mouse to the top-left corner of the screen. |

## Install (one time)
1. Copy this folder to **`D:\SuperAI`**
2. Double-click **`install.bat`**. It installs Python and Ollama, puts all models in `D:\SuperAI\models` (about 25 GB) and creates a desktop shortcut.
3. Start **SuperAI** from the desktop shortcut (or `run.bat`).
4. Optional: in ⚙️ Settings → Cloud expert, paste a Claude, OpenAI or Gemini API key for the extra-hard tasks.
5. Optional: **`build_exe.bat`** makes a real `SuperAI.exe` in `dist\SuperAI\`.

## Things to try
- `Find all Excel files on D: modified this month and make a summary in D:\Reports\summary.docx`
- `Analyse D:\Data\sales_2025.csv — top 10 customers and a monthly chart`
- `Open Chrome, go to gmail.com and tell me what's on the screen`
- `Learn everything about MT5 Expert Advisors and save it`
- `Index D:\Documents` → then `what did the METAC contract say about payment terms?`
- `Install VLC` → it searches winget and **asks you** before installing

## Keeping it yours forever
- Models: `D:\SuperAI\models`. Ollama installer copy: `D:\SuperAI\installers`. Memory: `D:\SuperAI\data\memory.db`.
- Back up the whole `D:\SuperAI` folder and it will work on any Windows PC, with no account or subscription needed.
- All code is plain Python that you own and can change. Add new tools in `tools\` with the `@tool` decorator.

## Change the brain
Settings → Brain → type any Ollama model name, then `ollama pull <name>`.
Good choices for 16 GB: `qwen3:14b` (fast), `gpt-oss:20b` (smarter), `qwen3-vl:8b` (vision).
With 64 GB RAM you can also run bigger models such as `qwen3:30b` (it will be slower, because it partly runs on the CPU).

## Folder map
```
main.py            start the app
core/              brain: config, LLM providers, agent loop, permissions
tools/             files, data (DuckDB), web, computer control, system/installs
vision/eyes.py     RJ Vision screen-understanding module
memory/            SQLite long-term memory + learning + file indexing
ui/                PySide6 desktop interface
```


## Author

**Rehan Jamal** — IT Manager / Senior Systems Administrator, Dubai, UAE
📧 [rehanjamal88@gmail.com](mailto:rehanjamal88@gmail.com) · more in [ABOUT-ME.md](ABOUT-ME.md)

Private files (settings with API keys, Google sign-in files, the IT desk database, AI models, the Android
signing key) are not in this repository - see `.gitignore`.
