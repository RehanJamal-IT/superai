"""Quick Gmail check for SuperAI - tells you exactly why e-mail is not working."""
import json
import os
import socket
import imaplib
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
c = json.load(open("config.json", encoding="utf-8"))
host = c.get("imap_host", "imap.gmail.com")
em = c.get("email_address", "")
pw = (c.get("email_app_password", "") or "").replace(" ", "")

print("=" * 48)
print(" SuperAI - Gmail connection test")
print("=" * 48)
print("Email        :", em or "(empty!)")
print("IMAP host    :", host)
print("App password :", ("set, length " + str(len(pw))) if pw else "(empty!)")
print("-" * 48)

if not em or not pw:
    print(">> Email or App Password is empty.")
    print("   Open SuperAI > 🔌 Connectors > Gmail > Reconnect and enter them.")
    input("\nPress Enter to close...")
    sys.exit()

# 1) network / firewall
try:
    s = socket.create_connection((host, 993), timeout=10)
    s.close()
    print("[1] Port 993 reachable  : YES")
except Exception as e:
    print("[1] Port 993 reachable  : NO  ->", e)
    print("\n>> Your network/firewall is BLOCKING IMAP (port 993).")
    print("   Try a mobile hotspot to confirm, or ask the network team to")
    print("   allow outbound imap.gmail.com:993 (and smtp.gmail.com:465).")
    input("\nPress Enter to close...")
    sys.exit()

# 2) login
try:
    m = imaplib.IMAP4_SSL(host, 993, timeout=20)
    m.login(em, pw)
    t, d = m.select("INBOX", readonly=True)
    ids = m.search(None, "ALL")[1][0].split()
    print("[2] Sign-in            : OK")
    print("[3] Inbox messages seen:", len(ids))
    m.logout()
    print("\n>> SUCCESS - Gmail works from this PC.")
    print("   If SuperAI still can't check mail, tell Claude (it's a code issue, not Gmail).")
except imaplib.IMAP4.error as e:
    print("[2] Sign-in            : FAILED ->", e)
    print("\n>> Google rejected the sign-in. Do these in order:")
    print("   1) Turn ON 2-Step Verification: myaccount.google.com/security")
    print("   2) Create a NEW App Password:   myaccount.google.com/apppasswords")
    print("      (choose 'Mail' / 'Windows Computer'), copy the 16 letters.")
    print("   3) In SuperAI > 🔌 Connectors > Gmail > Reconnect, paste the new password.")
    print("   4) Make sure IMAP is ON: Gmail > Settings > Forwarding and POP/IMAP.")
except Exception as e:
    print("[2] Sign-in            : ERROR ->", type(e).__name__, e)

input("\nPress Enter to close...")
