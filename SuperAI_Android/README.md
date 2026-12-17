# SuperAI Mobile (Android)

The AI model runs **inside your phone** (Google LiteRT-LM, GPU accelerated) - no laptop, no account.
Internet is used **only** for the Markets tab (live prices, news, economic calendar).
Chats, memory and progress never leave the phone.

**Features:** chat (Urdu / Roman Urdu / English) · **📊 Markets**: EUR/USD, Gold, Silver, Wheat prices
every 5 s with mini charts, trend (D1/H1), RSI, support/resistance, likely range today/this week,
IF-UP / IF-DOWN zones, Forex Factory high-impact news in Dubai time (red warning 30 min before),
headlines from Bloomberg/FXStreet/ForexLive/Investing/Kitco/CNBC/MarketWatch, and **🧠 AI analysis**
button · **Outlook 24h** per symbol (direction + %, targets, invalidation) built from trend + RSI + news sentiment, with **past accuracy** measured automatically · news-website ranking + add your own RSS sites in Settings · **internet look-up**: if the AI doesn't know something, or the question is about news/latest/today, it searches the web (DuckDuckGo + Wikipedia), reads the top pages and answers with sources [1][2] - tap 🌐 to always search · when you ask about gold/EUR/market in chat, the live data is given to the AI automatically ·
Memory (`remember ...`) · Forex School (21 lessons + quiz) · lot-size calculator · GPU/CPU switch.

**📎 Files in chat:** tap 📎 (or in any app: Share -> SuperAI) to add pictures/screenshots, PDF (also scanned),
Word (.docx), Excel (.xlsx), PowerPoint (.pptx), CSV, text or code. Everything is read **on the phone**; the AI
summarises, answers questions, checks, translates, calculates, compares or rewrites. Big files are read part by part.
Under every answer: **💾 Save as file** -> Word (.docx), Excel (.xlsx), CSV or text.
(Old .doc/.xls/.ppt: open in Office and "Save as" the new format first.)

## 1. Build the APK (on the laptop, once)
1. Install Android Studio: `winget install -e --id Google.AndroidStudio`, open it once and finish the setup wizard.
2. Double-click **build_apk.bat** -> creates **SuperAI.apk** here.
   (Or: Android Studio -> Open this folder -> Build -> Build APK(s).)

## 2. Get the AI brain (once)
Download one `.litertlm` model on the laptop from huggingface.co/litert-community:
- **gemma-4-E4B-it-litert-lm** (~3.7 GB) - best quality (recommended for GT 30 Pro)
- **gemma-4-E2B-it-litert-lm** (~2.6 GB) - faster / lighter

## 3. Install on the phone
1. Copy **SuperAI.apk** and the **.litertlm** file to the phone's *Download* folder (USB cable).
2. Tap SuperAI.apk -> allow "install unknown apps" -> Install.
3. Open SuperAI -> Settings -> **Import model** -> pick the .litertlm file. Done - works offline forever.
