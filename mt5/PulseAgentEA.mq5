//+------------------------------------------------------------------+
//|                                                  PulseAgentEA.mq5 |
//|  Multi-symbol trend-following EA for the major pairs.            |
//|                                                                    |
//|  Logic: fast/slow SMA crossover on M15, H1 and D1. If 2 of 3     |
//|  timeframes agree -> signal (3 of 3 = slightly bigger lot).      |
//|  SL/TP from H1 ATR, trailing stop once in profit, early close if |
//|  the signal flips against an open position.                      |
//|                                                                    |
//|  HONESTY NOTE: moving-average crossover is the same family as    |
//|  ForexAgentEA, which failed honest walk-forward testing on these |
//|  pairs (in-sample Sharpe 5.23, out-of-sample -2.82). The filters |
//|  make it pickier; they do NOT prove an edge. Run on DEMO with    |
//|  DryRun=true for weeks and read the results (trades.csv / the    |
//|  SuperAI "Pulse EA" tab) before thinking about real money.       |
//|                                                                    |
//|  v1.1: ADX trend filter + RSI exhaustion filter.                 |
//|  v1.2 (fixes after review):                                       |
//|    - signals use the last CLOSED bar (the old version used the   |
//|      still-forming bar, so signals flickered and caused open/     |
//|      close whipsaw)                                               |
//|    - high-impact NEWS filter (MT5's own economic calendar): no   |
//|      new trades +/- NewsBlockMinutes around red news              |
//|    - trailing stop only starts once the trade is TrailStartATR x |
//|      ATR in profit (before, it tightened the stop immediately,   |
//|      even on a losing trade)                                      |
//|    - cooldown after a reversal close (no instant flip-flopping)   |
//|    - DryRun now runs VIRTUAL trades (SL/TP/trailing/reversal) and |
//|      records the results, so you can see if it would have made   |
//|      money. Real trades are recorded too.                         |
//|    - log lines only when something CHANGES (no spam every 30 s)  |
//|    - writes status.json + trades.csv to the MT5 Common\Files\    |
//|      PulseAgentEA folder for SuperAI's "Pulse EA" tab             |
//+------------------------------------------------------------------+
#property copyright "Personal use"
#property version   "1.20"

#include <Trade\Trade.mqh>
CTrade trade;

//---------------- Inputs ----------------
input string InpSymbols        = "EURUSD,GBPUSD,USDJPY,USDCHF,AUDUSD"; // comma-separated, exact Market Watch names
input int    MagicNumber       = 990066;
input bool   DryRun            = true;   // true = virtual trades only, never send an order
input bool   AllowLiveTrading  = false;  // must ALSO be true (with DryRun=false) before any real order is sent

input int    FastMA            = 5;
input int    SlowMA            = 20;
input int    ATRPeriod         = 14;
input double SL_ATR_Mult       = 1.2;    // stop-loss distance = ATR(H1) * this
input double TP_ATR_Mult       = 2.0;    // take-profit distance = ATR(H1) * this
input double Trail_ATR_Mult    = 1.0;    // trailing-stop distance
input double TrailStartATR     = 1.0;    // start trailing only after this many ATR in profit

input double LotMin            = 0.01;   // 2 of 3 timeframes agree
input double LotMax            = 0.02;   // 3 of 3 agree
input int    TimerSeconds      = 30;

input bool   SignalOnClosedBar = true;   // use the last closed bar (no flicker)
input bool   UseADXFilter      = true;
input int    ADXPeriod         = 14;
input double ADXThreshold      = 20.0;
input bool   UseRSIFilter      = true;
input int    RSIPeriod         = 14;
input double RSIOverbought     = 70.0;
input double RSIOversold       = 30.0;

input bool   UseNewsFilter     = true;   // MT5 economic calendar, HIGH importance only
input int    NewsBlockMinutes  = 30;     // no new trades from X min before until X min after
input int    CooldownMinutes   = 60;     // after a reversal close, wait before a new entry on that symbol
input bool   WriteStatusFiles  = true;   // status.json + trades.csv in Common\Files\PulseAgentEA

//---------------- Internal state ----------------
#define N_SYM 8
#define N_TF  3
string          g_symbols[N_SYM];
int             g_symCount = 0;
ENUM_TIMEFRAMES g_tfs[N_TF] = { PERIOD_M15, PERIOD_H1, PERIOD_D1 };
string          g_tfNames[N_TF] = { "M15", "H1", "D1" };

int g_fastHandle[N_SYM][N_TF];
int g_slowHandle[N_SYM][N_TF];
int g_atrHandle[N_SYM][N_TF];
int g_adxHandle[N_SYM][N_TF];
int g_rsiHandle[N_SYM];

enum SIGNAL { SIG_NONE, SIG_UP, SIG_DOWN };

struct VPos { bool active; int dir; double entry; double sl; double tp; double lot; datetime opened; };
VPos     g_v[N_SYM];
datetime g_lastExit[N_SYM];
string   g_lastLog[N_SYM];
string   g_state[N_SYM];

//+------------------------------------------------------------------+
string SigToStr(SIGNAL d) { if(d == SIG_UP) return("UP"); if(d == SIG_DOWN) return("DOWN"); return("flat"); }
bool   Virtual()          { return(DryRun || !AllowLiveTrading); }

int SymIndex(string sym) { for(int i = 0; i < g_symCount; i++) if(g_symbols[i] == sym) return(i); return(-1); }

void LogOnce(int i, string msg)
  {
   if(g_lastLog[i] == msg) return;
   g_lastLog[i] = msg;
   Print("PulseAgentEA ", msg);
  }

int ParseSymbols(string csv, string &out[], int maxCount)
  {
   string parts[];
   int n = StringSplit(csv, StringGetCharacter(",", 0), parts);
   int count = 0;
   for(int i = 0; i < n && count < maxCount; i++)
     {
      string s = parts[i];
      StringTrimLeft(s); StringTrimRight(s);
      if(StringLen(s) > 0) { out[count] = s; count++; }
     }
   return(count);
  }

//---------------- files for SuperAI ----------------
void AppendTrade(string line)
  {
   if(!WriteStatusFiles) return;
   string fn = "PulseAgentEA\\trades.csv";
   bool exists = FileIsExist(fn, FILE_COMMON);
   int h = FileOpen(fn, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE) return;
   FileSeek(h, 0, SEEK_END);
   if(!exists) FileWriteString(h, "opened,closed,symbol,side,lot,entry,exit,reason,profit,mode\r\n");
   FileWriteString(h, line + "\r\n");
   FileClose(h);
  }

string J(string s) { StringReplace(s, "\\", "/"); StringReplace(s, "\"", "'"); return("\"" + s + "\""); }

//---------------- news (MT5 economic calendar) ----------------
bool NewsBlocked(string sym, string &why)
  {
   why = "";
   if(!UseNewsFilter) return(false);
   string cur[2];
   cur[0] = SymbolInfoString(sym, SYMBOL_CURRENCY_BASE);
   cur[1] = SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT);
   datetime now = TimeTradeServer();
   for(int c = 0; c < 2; c++)
     {
      if(cur[c] == "") continue;
      MqlCalendarValue vals[];
      int n = CalendarValueHistory(vals, now - NewsBlockMinutes * 60, now + NewsBlockMinutes * 60, NULL, cur[c]);
      for(int k = 0; k < n; k++)
        {
         MqlCalendarEvent ev;
         if(!CalendarEventById(vals[k].event_id, ev)) continue;
         if(ev.importance == CALENDAR_IMPORTANCE_HIGH)
           {
            why = cur[c] + " " + ev.name + " " + TimeToString(vals[k].time, TIME_MINUTES) + " (server time)";
            return(true);
           }
        }
     }
   return(false);
  }

string NextHighNews()
  {
   datetime now = TimeTradeServer();
   datetime best = 0;
   string txt = "none in the next 24 h";
   string done = ",";
   for(int i = 0; i < g_symCount; i++)
     {
      string cur[2];
      cur[0] = SymbolInfoString(g_symbols[i], SYMBOL_CURRENCY_BASE);
      cur[1] = SymbolInfoString(g_symbols[i], SYMBOL_CURRENCY_PROFIT);
      for(int c = 0; c < 2; c++)
        {
         if(cur[c] == "" || StringFind(done, "," + cur[c] + ",") >= 0) continue;
         done += cur[c] + ",";
         MqlCalendarValue vals[];
         int n = CalendarValueHistory(vals, now, now + 24 * 3600, NULL, cur[c]);
         for(int k = 0; k < n; k++)
           {
            MqlCalendarEvent ev;
            if(!CalendarEventById(vals[k].event_id, ev) || ev.importance != CALENDAR_IMPORTANCE_HIGH) continue;
            if(best == 0 || vals[k].time < best)
              {
               best = vals[k].time;
               txt = cur[c] + " " + ev.name + " in " + IntegerToString((int)((best - now) / 60)) + " min";
              }
           }
        }
     }
   return(txt);
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   g_symCount = ParseSymbols(InpSymbols, g_symbols, N_SYM);
   if(g_symCount == 0) { Print("PulseAgentEA: no symbols parsed from InpSymbols, stopping."); return(INIT_FAILED); }

   for(int i = 0; i < g_symCount; i++)
     {
      if(!SymbolSelect(g_symbols[i], true))
         Print("PulseAgentEA: could not select symbol '", g_symbols[i], "' - check the exact name in Market Watch.");
      for(int j = 0; j < N_TF; j++)
        {
         g_fastHandle[i][j] = iMA(g_symbols[i], g_tfs[j], FastMA, 0, MODE_SMA, PRICE_CLOSE);
         g_slowHandle[i][j] = iMA(g_symbols[i], g_tfs[j], SlowMA, 0, MODE_SMA, PRICE_CLOSE);
         g_atrHandle[i][j]  = iATR(g_symbols[i], g_tfs[j], ATRPeriod);
         g_adxHandle[i][j]  = iADX(g_symbols[i], g_tfs[j], ADXPeriod);
         if(g_fastHandle[i][j] == INVALID_HANDLE || g_slowHandle[i][j] == INVALID_HANDLE ||
            g_atrHandle[i][j] == INVALID_HANDLE || g_adxHandle[i][j] == INVALID_HANDLE)
            Print("PulseAgentEA: failed to create indicator handle for ", g_symbols[i], " ", g_tfNames[j]);
        }
      g_rsiHandle[i] = iRSI(g_symbols[i], PERIOD_H1, RSIPeriod, PRICE_CLOSE);
      g_v[i].active = false;
      g_lastExit[i] = 0;
      g_lastLog[i] = "";
      g_state[i] = "";
     }

   trade.SetExpertMagicNumber(MagicNumber);
   EventSetTimer(TimerSeconds < 5 ? 5 : TimerSeconds);
   Print("PulseAgentEA v1.20 initialized. DryRun=", DryRun, " AllowLiveTrading=", AllowLiveTrading,
         " Symbols=", InpSymbols, Virtual() ? "  (VIRTUAL trades only)" : "  (REAL orders!)");
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason) { EventKillTimer(); Comment(""); }
void OnTick() { }

//---------------- record real closes (SL/TP/manual/EA) ----------------
void OnTradeTransaction(const MqlTradeTransaction &tr, const MqlTradeRequest &rq, const MqlTradeResult &rs)
  {
   if(tr.type != TRADE_TRANSACTION_DEAL_ADD) return;
   if(!HistoryDealSelect(tr.deal)) return;
   if(HistoryDealGetInteger(tr.deal, DEAL_MAGIC) != MagicNumber) return;
   if(HistoryDealGetInteger(tr.deal, DEAL_ENTRY) != DEAL_ENTRY_OUT) return;
   string sym   = HistoryDealGetString(tr.deal, DEAL_SYMBOL);
   double prof  = HistoryDealGetDouble(tr.deal, DEAL_PROFIT) + HistoryDealGetDouble(tr.deal, DEAL_SWAP) +
                  HistoryDealGetDouble(tr.deal, DEAL_COMMISSION);
   string side  = (HistoryDealGetInteger(tr.deal, DEAL_TYPE) == DEAL_TYPE_SELL) ? "BUY" : "SELL"; // closing deal is opposite
   int digits   = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   AppendTrade(StringFormat(",%s,%s,%s,%.2f,,%s,closed,%.2f,LIVE", TimeToString(TimeCurrent()), sym, side,
               HistoryDealGetDouble(tr.deal, DEAL_VOLUME), DoubleToString(HistoryDealGetDouble(tr.deal, DEAL_PRICE), digits), prof));
   int i = SymIndex(sym);
   if(i >= 0) g_lastExit[i] = TimeCurrent();
  }

//---------------- virtual trades (DryRun) ----------------
void CloseVirtual(int i, string sym, double exitP, string reason, int digits)
  {
   double p = 0;
   if(!OrderCalcProfit(g_v[i].dir > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, sym, g_v[i].lot, g_v[i].entry, exitP, p)) p = 0;
   AppendTrade(StringFormat("%s,%s,%s,%s,%.2f,%s,%s,%s,%.2f,VIRTUAL", TimeToString(g_v[i].opened), TimeToString(TimeCurrent()),
               sym, g_v[i].dir > 0 ? "BUY" : "SELL", g_v[i].lot, DoubleToString(g_v[i].entry, digits),
               DoubleToString(exitP, digits), reason, p));
   Print("PulseAgentEA [VIRTUAL] closed ", (g_v[i].dir > 0 ? "BUY " : "SELL "), sym, " at ", DoubleToString(exitP, digits),
         " (", reason, ") result ", DoubleToString(p, 2));
   g_v[i].active = false;
   g_lastExit[i] = TimeCurrent();
  }

//+------------------------------------------------------------------+
void ManageSymbol(int i, string sym, SIGNAL signal, int agree, double atr, int digits, string block);

//+------------------------------------------------------------------+
void OnTimer()
  {
   string panel = "PulseAgentEA v1.20  |  Magic " + IntegerToString(MagicNumber) + "  |  " +
                  (Virtual() ? "VIRTUAL (DryRun)" : "LIVE ORDERS") + "\n";
   panel += "-------------------------------------------------------------\n";
   string js = "{\"time\":" + J(TimeToString(TimeLocal(), TIME_DATE | TIME_SECONDS)) +
               ",\"mode\":" + J(Virtual() ? "VIRTUAL" : "LIVE") + ",\"magic\":" + IntegerToString(MagicNumber) +
               ",\"nextNews\":" + J(UseNewsFilter ? NextHighNews() : "news filter off") + ",\"symbols\":[";
   int sh = SignalOnClosedBar ? 1 : 0;

   for(int i = 0; i < g_symCount; i++)
     {
      string sym = g_symbols[i];
      SIGNAL dirs[N_TF];
      double adxVal[N_TF];
      bool ok = true;
      for(int j = 0; j < N_TF; j++)
        {
         double fb[], sb[];
         ArraySetAsSeries(fb, true); ArraySetAsSeries(sb, true);
         adxVal[j] = 0;
         if(CopyBuffer(g_fastHandle[i][j], 0, sh, 1, fb) < 1 || CopyBuffer(g_slowHandle[i][j], 0, sh, 1, sb) < 1)
           { ok = false; dirs[j] = SIG_NONE; continue; }
         dirs[j] = (fb[0] > sb[0]) ? SIG_UP : (fb[0] < sb[0]) ? SIG_DOWN : SIG_NONE;
         if(UseADXFilter)
           {
            double ab[]; ArraySetAsSeries(ab, true);
            if(CopyBuffer(g_adxHandle[i][j], 0, sh, 1, ab) >= 1)
              { adxVal[j] = ab[0]; if(adxVal[j] < ADXThreshold) dirs[j] = SIG_NONE; }
           }
        }
      if(!ok) { panel += sym + ": waiting for indicator history...\n"; continue; }

      int up = 0, dn = 0;
      for(int j = 0; j < N_TF; j++) { if(dirs[j] == SIG_UP) up++; if(dirs[j] == SIG_DOWN) dn++; }
      SIGNAL signal = (up >= 2) ? SIG_UP : (dn >= 2) ? SIG_DOWN : SIG_NONE;
      int agree = (up > dn) ? up : dn;

      double atr = 0, rsi = -1;
      double b1[]; ArraySetAsSeries(b1, true);
      if(CopyBuffer(g_atrHandle[i][1], 0, sh, 1, b1) >= 1) atr = b1[0];
      double b2[]; ArraySetAsSeries(b2, true);
      if(CopyBuffer(g_rsiHandle[i], 0, sh, 1, b2) >= 1) rsi = b2[0];

      bool exhausted = UseRSIFilter && rsi >= 0 &&
                       ((signal == SIG_UP && rsi >= RSIOverbought) || (signal == SIG_DOWN && rsi <= RSIOversold));
      string newsWhy;
      bool news = NewsBlocked(sym, newsWhy);
      bool cooling = (TimeCurrent() - g_lastExit[i]) < CooldownMinutes * 60;

      double bid = SymbolInfoDouble(sym, SYMBOL_BID);
      int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);

      string block = "";
      if(exhausted) block = "RSI exhausted";
      else if(news) block = "news: " + newsWhy;
      else if(cooling) block = "cooldown after close";

      g_state[i] = "";
      ManageSymbol(i, sym, signal, agree, atr, digits, block);

      string sig = (signal == SIG_UP) ? "BUY" : (signal == SIG_DOWN) ? "SELL" : "wait";
      panel += sym + "  " + DoubleToString(bid, digits) + "  M15:" + SigToStr(dirs[0]) + " H1:" + SigToStr(dirs[1]) +
               " D1:" + SigToStr(dirs[2]) + "  ADX " + DoubleToString(adxVal[1], 1) + "  RSI " + DoubleToString(rsi, 1) +
               "  -> " + sig + " (" + IntegerToString(agree) + "/3)" + (block != "" ? "  [" + block + "]" : "") +
               (g_state[i] != "" ? "  | " + g_state[i] : "") + "\n";

      if(i > 0) js += ",";
      js += "{\"sym\":" + J(sym) + ",\"bid\":" + DoubleToString(bid, digits) +
            ",\"m15\":" + J(SigToStr(dirs[0])) + ",\"h1\":" + J(SigToStr(dirs[1])) + ",\"d1\":" + J(SigToStr(dirs[2])) +
            ",\"adx\":" + DoubleToString(adxVal[1], 1) + ",\"rsi\":" + DoubleToString(rsi, 1) +
            ",\"signal\":" + J(sig) + ",\"agree\":" + IntegerToString(agree) +
            ",\"block\":" + J(block) + ",\"position\":" + J(g_state[i]) + "}";
     }
   js += "]}";
   Comment(panel);

   if(WriteStatusFiles)
     {
      int h = FileOpen("PulseAgentEA\\status.json", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
      if(h != INVALID_HANDLE) { FileWriteString(h, js); FileClose(h); }
     }
  }

//+------------------------------------------------------------------+
//| Open / close / trail one symbol (real or virtual)                |
//+------------------------------------------------------------------+
void ManageSymbol(int i, string sym, SIGNAL signal, int agree, double atr, int digits, string block)
  {
   double ask = SymbolInfoDouble(sym, SYMBOL_ASK);
   double bid = SymbolInfoDouble(sym, SYMBOL_BID);

   // ---------- VIRTUAL ----------
   if(Virtual())
     {
      if(g_v[i].active)
        {
         string reason = "";
         if(g_v[i].dir > 0) { if(bid <= g_v[i].sl) reason = "SL"; else if(bid >= g_v[i].tp) reason = "TP"; }
         else               { if(ask >= g_v[i].sl) reason = "SL"; else if(ask <= g_v[i].tp) reason = "TP"; }
         if(reason == "" && ((g_v[i].dir > 0 && signal == SIG_DOWN) || (g_v[i].dir < 0 && signal == SIG_UP))) reason = "reversal";
         if(reason != "")
           {
            double exitP = (reason == "SL") ? g_v[i].sl : (reason == "TP") ? g_v[i].tp : (g_v[i].dir > 0 ? bid : ask);
            CloseVirtual(i, sym, exitP, reason, digits);
            return;
           }
         if(atr > 0)
           {
            double prof = (g_v[i].dir > 0) ? bid - g_v[i].entry : g_v[i].entry - ask;
            if(prof >= atr * TrailStartATR)
              {
               if(g_v[i].dir > 0) { double ns = bid - atr * Trail_ATR_Mult; if(ns > g_v[i].sl) g_v[i].sl = ns; }
               else               { double ns = ask + atr * Trail_ATR_Mult; if(ns < g_v[i].sl) g_v[i].sl = ns; }
              }
           }
         double p = 0;
         OrderCalcProfit(g_v[i].dir > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, sym, g_v[i].lot, g_v[i].entry,
                         g_v[i].dir > 0 ? bid : ask, p);
         g_state[i] = StringFormat("virtual %s %.2f @ %s SL %s  P/L %.2f", g_v[i].dir > 0 ? "BUY" : "SELL", g_v[i].lot,
                                   DoubleToString(g_v[i].entry, digits), DoubleToString(g_v[i].sl, digits), p);
         return;
        }
      if(signal == SIG_NONE || atr <= 0) return;
      if(block != "") { LogOnce(i, "[SKIP] " + sym + " " + (signal == SIG_UP ? "BUY" : "SELL") + " - " + block); return; }
      g_v[i].active = true;
      g_v[i].dir    = (signal == SIG_UP) ? 1 : -1;
      g_v[i].entry  = (signal == SIG_UP) ? ask : bid;
      g_v[i].sl     = NormalizeDouble(g_v[i].entry - g_v[i].dir * atr * SL_ATR_Mult, digits);
      g_v[i].tp     = NormalizeDouble(g_v[i].entry + g_v[i].dir * atr * TP_ATR_Mult, digits);
      g_v[i].lot    = (agree >= 3) ? LotMax : LotMin;
      g_v[i].opened = TimeCurrent();
      LogOnce(i, StringFormat("[VIRTUAL] opened %s %s lot %.2f @ %s SL %s TP %s (%d/3)", signal == SIG_UP ? "BUY" : "SELL", sym,
              g_v[i].lot, DoubleToString(g_v[i].entry, digits), DoubleToString(g_v[i].sl, digits),
              DoubleToString(g_v[i].tp, digits), agree));
      return;
     }

   // ---------- REAL ----------
   ulong ticket = 0;
   ENUM_POSITION_TYPE posType = POSITION_TYPE_BUY;
   for(int p = PositionsTotal() - 1; p >= 0; p--)
     {
      ulong t = PositionGetTicket(p);
      if(t == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != sym || (int)PositionGetInteger(POSITION_MAGIC) != MagicNumber) continue;
      ticket = t;
      posType = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      break;
     }

   if(ticket != 0)
     {
      if((posType == POSITION_TYPE_BUY && signal == SIG_DOWN) || (posType == POSITION_TYPE_SELL && signal == SIG_UP))
        {
         if(trade.PositionClose(ticket)) LogOnce(i, "closed " + sym + " - signal reversed");
         return;
        }
      double price = PositionGetDouble(POSITION_PRICE_CURRENT);
      double open  = PositionGetDouble(POSITION_PRICE_OPEN);
      double curSL = PositionGetDouble(POSITION_SL);
      double curTP = PositionGetDouble(POSITION_TP);
      double prof  = (posType == POSITION_TYPE_BUY) ? price - open : open - price;
      if(atr > 0 && prof >= atr * TrailStartATR)
        {
         if(posType == POSITION_TYPE_BUY)
           { double ns = NormalizeDouble(price - atr * Trail_ATR_Mult, digits); if(ns > curSL) trade.PositionModify(ticket, ns, curTP); }
         else
           { double ns = NormalizeDouble(price + atr * Trail_ATR_Mult, digits); if(curSL == 0 || ns < curSL) trade.PositionModify(ticket, ns, curTP); }
        }
      g_state[i] = StringFormat("LIVE %s %.2f @ %s  P/L %.2f", posType == POSITION_TYPE_BUY ? "BUY" : "SELL",
                                PositionGetDouble(POSITION_VOLUME), DoubleToString(open, digits), PositionGetDouble(POSITION_PROFIT));
      return;
     }

   if(signal == SIG_NONE || atr <= 0) return;
   if(block != "") { LogOnce(i, "[SKIP] " + sym + " " + (signal == SIG_UP ? "BUY" : "SELL") + " - " + block); return; }

   double lot = (agree >= 3) ? LotMax : LotMin;
   if(signal == SIG_UP)
     {
      double sl = NormalizeDouble(ask - atr * SL_ATR_Mult, digits), tp = NormalizeDouble(ask + atr * TP_ATR_Mult, digits);
      if(trade.Buy(lot, sym, 0, sl, tp, "PulseAgentEA")) LogOnce(i, StringFormat("BUY %s %.2f SL %s TP %s", sym, lot,
                                                               DoubleToString(sl, digits), DoubleToString(tp, digits)));
      else LogOnce(i, "BUY " + sym + " rejected: " + trade.ResultRetcodeDescription());
     }
   else
     {
      double sl = NormalizeDouble(bid + atr * SL_ATR_Mult, digits), tp = NormalizeDouble(bid - atr * TP_ATR_Mult, digits);
      if(trade.Sell(lot, sym, 0, sl, tp, "PulseAgentEA")) LogOnce(i, StringFormat("SELL %s %.2f SL %s TP %s", sym, lot,
                                                                DoubleToString(sl, digits), DoubleToString(tp, digits)));
      else LogOnce(i, "SELL " + sym + " rejected: " + trade.ResultRetcodeDescription());
     }
  }
//+------------------------------------------------------------------+
