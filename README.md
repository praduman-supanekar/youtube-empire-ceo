# Master Empire CEO Bot (`youtube-empire-ceo`)

Zero-cost (₹0) nightly Commander Bot that monitors all 6 YouTube Shorts channels at **10:00 PM IST**, checks upload health + 24h view/subscriber deltas, runs Gemini/Groq CEO analysis, and sends one consolidated report to Telegram.

## Monitored Channels
1. `@PanchamDocs` (6:15 PM IST)
2. `@DoggoLogic` (6:45 PM IST)
3. `@MidnightPOV` (fallback `@PanchamPOV`, 7:15 PM IST)
4. `@ThePancham` (8:00 PM IST)
5. `@Inside_And_Beyond_01` (8:30 PM IST)
6. `@FlickMindRecaps` (9:00 PM IST)

## Required GitHub Repository Secrets
Go to **Repo -> Settings -> Secrets and variables -> Actions -> New repository secret** and add:
- `YOUTUBE_API_KEY` — Free YouTube Data API v3 API Key from Google Cloud Console (Credentials -> Create Credentials -> API key).
- `GEMINI_API_KEY` — Your free Gemini API key (optional fallback: `GROQ_API_KEY`).
- `TELEGRAM_BOT_TOKEN` — From `@BotFather` on Telegram.
- `TELEGRAM_CHAT_ID` — Your Telegram Chat ID (from `@userinfobot`).

## First Test (Safe Dry Run)
1. Go to **Actions -> Daily Empire CEO Report -> Run workflow**.
2. Tick **`dry_run` = `true`** and run.
3. Check the logs to verify all 6 channels show `OK` and the CEO report looks clean.
4. Once verified, run once with `dry_run = false` to test Telegram delivery!
