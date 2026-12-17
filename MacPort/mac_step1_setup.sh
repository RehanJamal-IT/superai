#!/bin/bash
# Run on the Mac. Safe: it only checks and tells you what to do; it installs nothing without asking.
echo "== Mac check =="; sw_vers; uname -m; sysctl -n hw.memsize | awk '{printf "RAM: %.0f GB\n",$1/1073741824}'
echo; echo "== Xcode command line tools =="
if xcode-select -p >/dev/null 2>&1; then echo "OK"; else echo "Missing. Run: xcode-select --install"; fi
echo; echo "== Xcode app =="
if [ -d /Applications/Xcode.app ]; then echo "OK"; else echo "Missing. Install Xcode (free) from the App Store - needed for Swift apps."; fi
echo; echo "== Swift =="; swift --version 2>/dev/null || echo "Missing (comes with Xcode)"
echo; echo "== Python (for Stage 1 fallback) =="; python3 --version 2>/dev/null || echo "Missing"
echo; echo "== Free disk =="; df -h / | tail -1
echo; echo "Next: open SWIFT_PLAN.md, Stage 1."
