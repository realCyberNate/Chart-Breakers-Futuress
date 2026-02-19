# Crypto Futures Signals Bot

## Overview
A Discord bot that auto-scans top MEXC futures pairs and generates trading signals with limit order entries, TP1/TP2/TP3 (RRR 1:2/1:3/1:5), and stop loss. Uses deep technical analysis with RSI, EMA, MACD, ATR, and support/resistance levels. Monitors prices in real-time and announces when targets or stop loss are hit.

## Current State
- Auto-scans top 40 MEXC futures pairs every 60 seconds
- **Daily limit: 5 signals max** — ranks by strength, posts only the strongest
- **Minimum strength: 67%** (score 4/6) — only high-confidence signals get called
- Real-time price monitor checks active signals every 15 seconds for TP/SL hits
- Sends signals and TP/SL hit announcements to a configured Discord channel
- Stores signal history in MongoDB with status tracking (active/completed/stopped)
- Daily signal count tracked in MongoDB, resets at midnight UTC
- Duplicate prevention: only allows re-calling signals after TP3 or SL hit
- Technical analysis: RSI(14), EMA(20/50), MACD(12,26,9), ATR(14), Swing S/R
- Limit orders only with entry at pullback levels near EMA/support/resistance
- RRR-based TP/SL: TP1=1:2, TP2=1:3, TP3=1:5 (independent of leverage)
- STRONG label requires score 5+ (83%), MODERATE for score 4 (67%)
- **Separate channels**: Signals, TP/SL alerts, and summaries each go to their own channel
- **Weekly PNL**: Auto-publishes every Monday at midnight UTC with simulated $100 capital at 20x leverage

## Architecture
- **main.py** - Bot entry point, auto-scan loop, price monitor, weekly PNL, Discord commands
- **config.py** - All settings, thresholds, API endpoints, channel IDs
- **scan.py** - Fetches top pairs from MEXC and kline data
- **analysis.py** - Deep TA: indicators, S/R, TP/SL calculation, signal scoring
- **message.py** - Discord embed builder for signals, TP/SL hits, weekly PNL
- **mongodb.py** - MongoDB connection, signal storage, weekly/daily queries

## Commands
- `!signal <PAIR>` - Get signal for a specific pair (e.g. `!signal BTC_USDT`)
- `!scan` - Manual scan of top pairs
- `!pnl` - View last week's PNL report
- `!commands` - Help

## Secrets
- `DISCORD_BOT_TOKEN` - Discord bot token (user dismissed Replit Discord integration, stored manually)
- `DISCORD_CHANNEL_ID` - Channel ID for auto-posting signals
- `DISCORD_ALERTS_CHANNEL_ID` - Channel ID for TP/SL hit alerts
- `DISCORD_SUMMARY_CHANNEL_ID` - Channel ID for scan summaries and weekly PNL
- `MONGODB_URI` - MongoDB connection string for signal history

## User Preferences
- Prefers MEXC over Binance (Binance blocked in their country)
- Wants Discord bot, not a web app
- Wants modular file structure
- Wants things kept simple / lean
