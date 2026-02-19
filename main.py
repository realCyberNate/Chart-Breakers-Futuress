import os
import asyncio
from datetime import datetime, time as dt_time

import discord
from discord.ext import commands, tasks

from config import (
    DISCORD_TOKEN, DISCORD_CHANNEL_ID, DISCORD_ALERTS_CHANNEL_ID,
    DISCORD_SUMMARY_CHANNEL_ID, DISCORD_PUBLIC_CHANNEL_ID, ROLE_ID,
    SCAN_INTERVAL_SECONDS, PRICE_CHECK_SECONDS
)
from scan import fetch_top_pairs, fetch_klines, fetch_current_prices
from analysis import analyze_pair
from message import build_signal_embed, build_public_signal_embed, build_scan_summary_embed, build_tp_hit_embed, build_sl_hit_embed, build_weekly_pnl_embed
from mongodb import (
    connect as mongo_connect, save_signal, is_duplicate_signal,
    get_active_signals, mark_tp_hit, mark_sl_hit, get_daily_remaining,
    get_weekly_signals, get_week_boundaries
)
from config import LEVERAGE

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    print(f"Bot is online as {bot.user}")
    print(f"Connected to {len(bot.guilds)} server(s)")

    mongo_connect()

    if DISCORD_CHANNEL_ID:
        channel = bot.get_channel(DISCORD_CHANNEL_ID)
        if isinstance(channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            print(f"[BOT] Signal channel: #{channel.name}")
        else:
            print(f"[BOT] WARNING: Could not find channel {DISCORD_CHANNEL_ID} or it is not a text channel")
    else:
        print("[BOT] No DISCORD_CHANNEL_ID set - auto-signals disabled")

    if DISCORD_ALERTS_CHANNEL_ID:
        alerts_ch = bot.get_channel(DISCORD_ALERTS_CHANNEL_ID)
        if isinstance(alerts_ch, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            print(f"[BOT] Alerts channel: #{alerts_ch.name}")
        else:
            print(f"[BOT] WARNING: Could not find alerts channel {DISCORD_ALERTS_CHANNEL_ID} or it is not a text channel")
    else:
        print("[BOT] No DISCORD_ALERTS_CHANNEL_ID set - TP/SL alerts go to signal channel")

    if DISCORD_SUMMARY_CHANNEL_ID:
        summary_ch = bot.get_channel(DISCORD_SUMMARY_CHANNEL_ID)
        if isinstance(summary_ch, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            print(f"[BOT] Summary channel: #{summary_ch.name}")
        else:
            print(f"[BOT] WARNING: Could not find summary channel {DISCORD_SUMMARY_CHANNEL_ID} or it is not a text channel")
    else:
        print("[BOT] No DISCORD_SUMMARY_CHANNEL_ID set - summaries go to signal channel")

    if DISCORD_PUBLIC_CHANNEL_ID:
        public_ch = bot.get_channel(DISCORD_PUBLIC_CHANNEL_ID)
        if isinstance(public_ch, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            print(f"[BOT] Public channel: #{public_ch.name}")
        else:
            print(f"[BOT] WARNING: Could not find public channel {DISCORD_PUBLIC_CHANNEL_ID} or it is not a text channel")
    else:
        print("[BOT] No DISCORD_PUBLIC_CHANNEL_ID set - public signals disabled")

    if not auto_scan.is_running():
        auto_scan.start()
    if not price_monitor.is_running():
        price_monitor.start()
    if not weekly_summary.is_running():
        weekly_summary.start()


@tasks.loop(seconds=SCAN_INTERVAL_SECONDS)
async def auto_scan():
    if not DISCORD_CHANNEL_ID:
        return

    channel = bot.get_channel(DISCORD_CHANNEL_ID)
    if not channel:
        print(f"[AUTO-SCAN] Cannot find channel {DISCORD_CHANNEL_ID}")
        return

    print(f"\n{'='*50}")
    print(f"[AUTO-SCAN] Starting scan at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"{'='*50}")

    remaining = await asyncio.to_thread(get_daily_remaining)
    if remaining <= 0:
        print("[AUTO-SCAN] Daily signal limit reached, skipping scan")
        return

    symbols = await asyncio.to_thread(fetch_top_pairs)
    if not symbols:
        print("[AUTO-SCAN] No pairs found, skipping")
        return

    candidates = []
    for i, sym in enumerate(symbols, 1):
        print(f"[AUTO-SCAN] ({i}/{len(symbols)}) Scanning {sym}...")
        df = await asyncio.to_thread(fetch_klines, sym)
        if df is None:
            print(f"[AUTO-SCAN] ({i}/{len(symbols)}) {sym} - no data")
            continue

        signal = await asyncio.to_thread(analyze_pair, sym, df)
        if signal is None:
            print(f"[AUTO-SCAN] ({i}/{len(symbols)}) {sym} - no signal")
            continue

        is_dup = await asyncio.to_thread(is_duplicate_signal, signal["symbol"], signal["direction"])
        if is_dup:
            print(f"[AUTO-SCAN] ({i}/{len(symbols)}) {sym} - duplicate (active signal exists), skipping")
            continue

        print(f"[AUTO-SCAN] ({i}/{len(symbols)}) {sym} - {signal['direction']} signal found! (score: {abs(signal['score'])})")
        candidates.append(signal)

    candidates.sort(key=lambda s: abs(s["score"]), reverse=True)
    top_signals = candidates[:remaining]

    public_channel = None
    if DISCORD_PUBLIC_CHANNEL_ID:
        public_channel = bot.get_channel(DISCORD_PUBLIC_CHANNEL_ID)

    signals_sent = []
    for signal in top_signals:
        signal["source"] = "auto_scan"
        await asyncio.to_thread(save_signal, signal)
        embed = build_signal_embed(signal)
        content = f"<@&{ROLE_ID}>" if ROLE_ID else None
        if isinstance(channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            await channel.send(content=content, embed=embed)
        if public_channel and isinstance(public_channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            public_embed = build_public_signal_embed(signal)
            await public_channel.send(content=content, embed=public_embed)
        signals_sent.append(signal)
        await asyncio.sleep(1)

    if signals_sent:
        summary = build_scan_summary_embed(
            len(symbols),
            len(signals_sent),
            [s["symbol"] for s in signals_sent]
        )
        if isinstance(channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            await channel.send(embed=summary)

    print(f"[AUTO-SCAN] Done. {len(signals_sent)} signals sent (daily remaining: {remaining - len(signals_sent)}), {len(candidates)} qualified out of {len(symbols)} scanned.")
    print(f"{'='*50}\n")


@auto_scan.before_loop
async def before_auto_scan():
    await bot.wait_until_ready()


@tasks.loop(seconds=PRICE_CHECK_SECONDS)
async def price_monitor():
    if not DISCORD_CHANNEL_ID:
        return

    alerts_channel = None
    if DISCORD_ALERTS_CHANNEL_ID:
        alerts_channel = bot.get_channel(DISCORD_ALERTS_CHANNEL_ID)
    if not alerts_channel:
        alerts_channel = bot.get_channel(DISCORD_CHANNEL_ID)
    if not alerts_channel:
        return

    active_signals = await asyncio.to_thread(get_active_signals)
    if not active_signals:
        return

    for s in active_signals:
        if not s.get("symbol_raw") and s.get("symbol"):
            sym = s["symbol"]
            if "USDT" in sym and "_" not in sym:
                s["symbol_raw"] = sym.replace("USDT", "_USDT")

    symbols_needed = list(set(s.get("symbol_raw", "") for s in active_signals if s.get("symbol_raw")))
    if not symbols_needed:
        return

    prices = await asyncio.to_thread(fetch_current_prices, symbols_needed)
    if not prices:
        return

    for signal in active_signals:
        symbol_raw = signal.get("symbol_raw", "")
        current_price = prices.get(symbol_raw)
        if current_price is None:
            continue

        direction = signal.get("direction", "")
        entry = signal.get("entry_price", 0)
        tp1 = signal.get("tp1", 0)
        tp2 = signal.get("tp2", 0)
        tp3 = signal.get("tp3", 0)
        sl = signal.get("sl", 0)
        signal_id = signal.get("_id")

        if not isinstance(alerts_channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            continue

        if direction == "LONG":
            if not signal.get("sl_hit") and current_price <= sl:
                print(f"[MONITOR] {signal.get('symbol')} SL HIT at {current_price} (target: {sl})")
                await asyncio.to_thread(mark_sl_hit, signal_id)
                embed = build_sl_hit_embed(signal, sl)
                content = f"<@&{ROLE_ID}>" if ROLE_ID else None
                await alerts_channel.send(content=content, embed=embed)
                continue

            highest_hit = None
            if not signal.get("tp3_hit") and current_price >= tp3:
                highest_hit = 3
            elif not signal.get("tp2_hit") and current_price >= tp2:
                highest_hit = 2
            elif not signal.get("tp1_hit") and current_price >= tp1:
                highest_hit = 1

            if highest_hit:
                for lvl in range(1, highest_hit + 1):
                    if not signal.get(f"tp{lvl}_hit"):
                        tp_price = signal.get(f"tp{lvl}", 0)
                        print(f"[MONITOR] {signal.get('symbol')} TP{lvl} HIT at {current_price} (target: {tp_price})")
                        await asyncio.to_thread(mark_tp_hit, signal_id, lvl)
                        embed = build_tp_hit_embed(signal, lvl, tp_price)
                        content = f"<@&{ROLE_ID}>" if ROLE_ID else None
                        await alerts_channel.send(content=content, embed=embed)
                        await asyncio.sleep(0.5)

        elif direction == "SHORT":
            if not signal.get("sl_hit") and current_price >= sl:
                print(f"[MONITOR] {signal.get('symbol')} SL HIT at {current_price} (target: {sl})")
                await asyncio.to_thread(mark_sl_hit, signal_id)
                embed = build_sl_hit_embed(signal, sl)
                content = f"<@&{ROLE_ID}>" if ROLE_ID else None
                await alerts_channel.send(content=content, embed=embed)
                continue

            highest_hit = None
            if not signal.get("tp3_hit") and current_price <= tp3:
                highest_hit = 3
            elif not signal.get("tp2_hit") and current_price <= tp2:
                highest_hit = 2
            elif not signal.get("tp1_hit") and current_price <= tp1:
                highest_hit = 1

            if highest_hit:
                for lvl in range(1, highest_hit + 1):
                    if not signal.get(f"tp{lvl}_hit"):
                        tp_price = signal.get(f"tp{lvl}", 0)
                        print(f"[MONITOR] {signal.get('symbol')} TP{lvl} HIT at {current_price} (target: {tp_price})")
                        await asyncio.to_thread(mark_tp_hit, signal_id, lvl)
                        embed = build_tp_hit_embed(signal, lvl, tp_price)
                        content = f"<@&{ROLE_ID}>" if ROLE_ID else None
                        await alerts_channel.send(content=content, embed=embed)
                        await asyncio.sleep(0.5)


@price_monitor.before_loop
async def before_price_monitor():
    await bot.wait_until_ready()


def calculate_weekly_pnl(signals):
    starting_capital = 100.0
    balance = starting_capital
    leverage = LEVERAGE
    total_trades = len(signals)
    wins = 0
    losses = 0
    tp1_hits = 0
    tp2_hits = 0
    tp3_hits = 0
    sl_hits = 0
    still_active = 0
    total_profit = 0.0
    total_loss = 0.0
    trade_details = []

    if total_trades == 0:
        return None

    position_size = starting_capital / max(total_trades, 1)

    for s in signals:
        entry = s.get("entry_price", 0)
        direction = s.get("direction", "")
        symbol = s.get("symbol", "?")

        if entry == 0:
            continue

        if s.get("tp3_hit"):
            tp_price = s.get("tp3", entry)
            tp3_hits += 1
            tp2_hits += 1
            tp1_hits += 1
            if direction == "LONG":
                pct = ((tp_price - entry) / entry) * 100
            else:
                pct = ((entry - tp_price) / entry) * 100
            profit = position_size * (pct / 100) * leverage
            total_profit += profit
            balance += profit
            wins += 1
            trade_details.append(f"\U0001f7e2 {symbol} TP3 +${profit:.2f}")
        elif s.get("tp2_hit"):
            tp_price = s.get("tp2", entry)
            tp2_hits += 1
            tp1_hits += 1
            if direction == "LONG":
                pct = ((tp_price - entry) / entry) * 100
            else:
                pct = ((entry - tp_price) / entry) * 100
            profit = position_size * (pct / 100) * leverage
            total_profit += profit
            balance += profit
            wins += 1
            trade_details.append(f"\U0001f7e2 {symbol} TP2 +${profit:.2f}")
        elif s.get("tp1_hit"):
            tp_price = s.get("tp1", entry)
            tp1_hits += 1
            if direction == "LONG":
                pct = ((tp_price - entry) / entry) * 100
            else:
                pct = ((entry - tp_price) / entry) * 100
            profit = position_size * (pct / 100) * leverage
            total_profit += profit
            balance += profit
            wins += 1
            trade_details.append(f"\U0001f7e2 {symbol} TP1 +${profit:.2f}")
        elif s.get("sl_hit"):
            sl_price = s.get("sl", entry)
            sl_hits += 1
            if direction == "LONG":
                pct = ((entry - sl_price) / entry) * 100
            else:
                pct = ((sl_price - entry) / entry) * 100
            loss = position_size * (pct / 100) * leverage
            total_loss += loss
            balance -= loss
            losses += 1
            trade_details.append(f"\U0001f534 {symbol} SL -${loss:.2f}")
        else:
            still_active += 1
            trade_details.append(f"\u23F3 {symbol} still active")

    resolved = wins + losses
    win_rate = (wins / resolved * 100) if resolved > 0 else 0
    net_pnl = total_profit - total_loss
    roi = (net_pnl / starting_capital) * 100

    week_start, week_end = get_week_boundaries()
    week_label = f"{week_start.strftime('%b %d')} - {week_end.strftime('%b %d, %Y')}"

    return {
        "week_label": week_label,
        "starting_capital": starting_capital,
        "final_balance": balance,
        "net_pnl": net_pnl,
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
        "tp1_hits": tp1_hits,
        "tp2_hits": tp2_hits,
        "tp3_hits": tp3_hits,
        "sl_hits": sl_hits,
        "still_active": still_active,
        "total_profit": total_profit,
        "total_loss": total_loss,
        "roi": roi,
        "trade_details": trade_details,
    }


@tasks.loop(time=dt_time(hour=0, minute=0))
async def weekly_summary():
    now = datetime.utcnow()
    if now.weekday() != 0:
        return

    summary_channel = None
    if DISCORD_SUMMARY_CHANNEL_ID:
        summary_channel = bot.get_channel(DISCORD_SUMMARY_CHANNEL_ID)
    if not summary_channel and DISCORD_CHANNEL_ID:
        summary_channel = bot.get_channel(DISCORD_CHANNEL_ID)
    if not summary_channel:
        return

    week_start, week_end = get_week_boundaries()
    signals = await asyncio.to_thread(get_weekly_signals, week_start, week_end)

    if not signals:
        print("[WEEKLY] No signals from last week, skipping summary")
        return

    pnl_data = calculate_weekly_pnl(signals)
    if pnl_data is None:
        return

    print(f"[WEEKLY] Publishing weekly PNL: {pnl_data['net_pnl']:.2f} from {pnl_data['total_trades']} trades")
    embed = build_weekly_pnl_embed(pnl_data)
    if isinstance(summary_channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
        await summary_channel.send(embed=embed)


@weekly_summary.before_loop
async def before_weekly_summary():
    await bot.wait_until_ready()


@bot.command(name="pnl")
async def pnl_cmd(ctx):
    async with ctx.typing():
        week_start, week_end = get_week_boundaries()
        signals = await asyncio.to_thread(get_weekly_signals, week_start, week_end)

    if not signals:
        if isinstance(ctx.channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            await ctx.send("No signals from last week to report on.")
        return

    pnl_data = calculate_weekly_pnl(signals)
    if pnl_data is None:
        if isinstance(ctx.channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
            await ctx.send("Not enough data to generate a PNL report.")
        return

    embed = build_weekly_pnl_embed(pnl_data)
    if isinstance(ctx.channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel)):
        await ctx.send(embed=embed)




if __name__ == "__main__":
    if not DISCORD_TOKEN:
        print("ERROR: DISCORD_BOT_TOKEN not set!")
        exit(1)
    print("[BOT] Starting...")
    bot.run(DISCORD_TOKEN)
