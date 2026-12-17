"""
TRADE RISK CHECK - READ-ONLY. Places no orders and changes no settings.

Run it from E:\\SuperAI:   python risk_check.py

It shows, before you place a trade:
  * how much you lose if the stop-loss is hit (including commission)
  * how much you make if the take-profit is hit (after commission)
  * the reward:risk ratio, and the loss as a % of your balance
"""

CONTRACT = 100000          # one standard lot = 100,000 units (EURUSD, AUDUSD, ...)
MAX_RISK_PCT = 2.0         # warn when one trade risks more than this % of the balance


def ask(prompt, default):
    raw = input(f"{prompt} [{default}]: ").strip()
    return float(raw) if raw else float(default)


def main():
    print("TRADE RISK CHECK - no orders are placed.\n")
    balance = ask("Account balance (USD)", 376.37)
    lots = ask("Lot size (e.g. 0.01)", 0.01)
    entry = ask("Entry price", 1.0950)
    stop = ask("Stop-loss price", 1.0930)
    target = ask("Take-profit price", 1.0990)
    comm = ask("Commission per 0.01 lot, per side (USD)", 0.12)
    sides = int(ask("Commission charged on open AND close? (2 = yes, 1 = open only)", 2))

    price_loss = abs(entry - stop) * CONTRACT * lots
    price_profit = abs(target - entry) * CONTRACT * lots
    commission = comm * (lots / 0.01) * sides
    total_loss = price_loss + commission
    total_profit = price_profit - commission
    rr = price_profit / price_loss if price_loss else 0
    pct = total_loss / balance * 100 if balance else 0

    print()
    print(f"If stop-loss is hit:   loss {total_loss:.2f} USD "
          f"(price move {price_loss:.2f} + commission {commission:.2f})")
    print(f"If take-profit is hit: profit {total_profit:.2f} USD after commission")
    print(f"Reward : risk = {rr:.2f} : 1 (before commission)")
    print(f"Loss as % of balance: {pct:.1f}%")
    if pct > MAX_RISK_PCT:
        print(f"WARNING: this trade risks more than {MAX_RISK_PCT}% of your balance.")
    if total_profit <= 0:
        print("WARNING: commission is bigger than the profit target. This trade cannot win after costs.")
    print("\nNote: the price formula is for USD-quoted pairs such as EURUSD and AUDUSD.")


if __name__ == "__main__":
    main()
