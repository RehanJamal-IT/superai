"""Tests SuperAI voice input on this PC - shows the exact error if any."""
import os
import sys
import traceback

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 50)
print(" SuperAI - voice (microphone) test")
print("=" * 50)

# 1) libs
for mod in ("sounddevice", "faster_whisper", "numpy"):
    try:
        __import__(mod)
        print(f"[ok] {mod} installed")
    except Exception as e:
        print(f"[MISSING] {mod}: {e}  ->  run Install_Voice.bat")
        input("\nPress Enter...")
        sys.exit()

# 2) list microphones
try:
    import sounddevice as sd
    print("\nInput devices (microphones):")
    for i, d in enumerate(sd.query_devices()):
        if d.get("max_input_channels", 0) > 0:
            print(f"   [{i}] {d['name']}")
    print("Default input:", sd.query_devices(kind="input")["name"])
except Exception:
    print("Could not list microphones:")
    traceback.print_exc()

# 3) record + transcribe
try:
    from ui import voice
    print("\n>>> SPEAK NOW for a few seconds (say something in Urdu or English)...")
    text = voice.listen(max_sec=8)
    print("\n----- HEARD -----")
    print(repr(text))
    print("-----------------")
    if text.strip():
        print("\n>> SUCCESS - voice works. If 🎙 Talk still fails, restart SuperAI.")
    else:
        print("\n>> Recorded but nothing recognised. Check the mic is not muted,")
        print("   the right microphone is the default, and speak louder/closer.")
except Exception:
    print("\n----- ERROR (this is the real reason) -----")
    traceback.print_exc()
    print("-------------------------------------------")

input("\nPress Enter to close...")
