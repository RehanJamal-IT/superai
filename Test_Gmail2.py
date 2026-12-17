"""Runs SuperAI's OWN check_email() so we see the exact error (if any)."""
import os
import sys
import traceback

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 48)
print(" SuperAI - internal e-mail test (check_email)")
print("=" * 48)

try:
    from tools import email_tools
    print("email_tools imported OK")
except Exception:
    print("IMPORT FAILED:")
    traceback.print_exc()
    input("\nPress Enter...")
    sys.exit()

try:
    print("\nCalling check_email(query='category:primary', days=3, max_results=5) ...\n")
    r = email_tools.check_email(query="category:primary", days=3, max_results=5)
    print("----- RESULT -----")
    print((r or "(empty)")[:3000])
    print("------------------")
    print("\n>> If you see e-mails above, check_email works. The problem is in the")
    print("   Email Assistant tab display - tell Claude.")
except Exception:
    print("----- ERROR (this is the real reason) -----")
    traceback.print_exc()
    print("-------------------------------------------")

input("\nPress Enter to close...")
