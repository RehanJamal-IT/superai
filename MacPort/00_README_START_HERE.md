# SuperAI -> Apple Mac (MacBook Air M-series) : START HERE

Folder contents
- SWIFT_PLAN.md          the complete step-by-step plan (read first)
- PORT_PROMPTS.md        ready prompts: paste one per tool to convert Python -> Swift
- copy_to_usb.bat        (Windows) copies the SuperAI SOURCE code to the USB, without the big model/data folders
- mac_step1_setup.sh     (Mac) checks/install the basics
- swift_starter/         two Swift files for the first working chat window (SwiftUI)

On Windows (before leaving the PC)
1. Plug in the USB. Double-click copy_to_usb.bat, type the USB letter (example E) when asked.
2. Copy this MacPort folder to the USB as well.

On the Mac
1. Open Terminal, run:  bash /Volumes/<USB-NAME>/MacPort/mac_step1_setup.sh
2. Follow SWIFT_PLAN.md from Stage 1.

Honest note: nothing here was tested on a Mac (the author only had Windows/Linux). Swift/MLX package
names and APIs change often - when a step fails, copy the exact error into Claude/Xcode's AI and continue.
