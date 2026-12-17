"""
SuperAI TRADING ASSISTANT - quick window in PowerShell. READ-ONLY, places NO orders.

Run from E:\\SuperAI with MT5 open:
    .venv\\Scripts\\python trade_assistant.py

1 = market mood + news for EURUSD and NAS100
2 = check a trade idea before you place it yourself
"""
from tools import trade_assistant as A


def ask(prompt, default=None, cast=str):
    while True:
        raw = input(f"{prompt}{f' [{default}]' if default is not None else ''}: ").strip()
        if not raw and default is not None:
            return default
        try:
            return cast(raw)
        except ValueError:
            print("   please type a number")


def main():
    print("SuperAI Trading Assistant (read-only - it never places trades)\n")
    while True:
        print("1 = market mood + news    2 = check a trade    q = quit")
        choice = input("> ").strip().lower()
        if choice == "1":
            syms = ask("Symbols", "EURUSD,NAS100")
            print("\n" + A.market_mood(syms) + "\n")
        elif choice == "2":
            sym = ask("Symbol", "EURUSD").upper()
            side = ask("BUY or SELL", "BUY").upper()
            lot = ask("Lot", 0.01, float)
            entry = ask("Entry price (0 = live price)", 0.0, float)
            stop = ask("Stop-loss price", cast=float)
            target = ask("Take-profit price", cast=float)
            print("\n" + A.trade_check(sym, side, lot, stop, target, entry) + "\n")
        elif choice in ("q", "quit", "exit"):
            break


if __name__ == "__main__":
    main()
