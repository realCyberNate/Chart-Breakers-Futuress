from datetime import datetime
import discord

BANNER_IMAGE = "https://cdn.discordapp.com/attachments/981198691648028673/1472298473134100533/chartbreakers.gif"


def get_direction_emoji(direction):
    if direction == "LONG":
        return "\U0001f7e2"
    return "\U0001f534"


def get_strength_label(strength, direction):
    if strength == "STRONG":
        emoji = "\U0001f7e2\U0001f7e2" if direction == "LONG" else "\U0001f534\U0001f534"
        return f"{emoji} STRONG {direction}"
    emoji = get_direction_emoji(direction)
    return f"{emoji} {direction}"


def format_price(price):
    if price >= 1000:
        return f"${price:,.2f}"
    elif price >= 1:
        return f"${price:,.4f}"
    else:
        return f"${price:.6f}"


def build_signal_embed(signal_data):
    direction = signal_data["direction"]
    color = 0x00ff00 if direction == "LONG" else 0xff0000

    title = f"{get_strength_label(signal_data['signal_strength'], direction)} | {signal_data['symbol']}"

    embed = discord.Embed(
        title=title,
        color=color,
        timestamp=datetime.utcnow(),
    )

    embed.add_field(name="Entry (LIMIT)", value=format_price(signal_data["entry_price"]), inline=True)
    embed.add_field(name="Current Price", value=format_price(signal_data["current_price"]), inline=True)
    embed.add_field(name="Leverage", value=f"{signal_data['leverage']}x", inline=True)

    embed.add_field(
        name=f"\U0001f3af TP1 (1:{signal_data['rrr_tp1']})",
        value=format_price(signal_data["tp1"]),
        inline=True
    )
    embed.add_field(
        name=f"\U0001f3af TP2 (1:{signal_data['rrr_tp2']})",
        value=format_price(signal_data["tp2"]),
        inline=True
    )
    embed.add_field(
        name=f"\U0001f3af TP3 (1:{signal_data['rrr_tp3']})",
        value=format_price(signal_data["tp3"]),
        inline=True
    )

    embed.add_field(name="\U0001f6d1 Stop Loss", value=format_price(signal_data["sl"]), inline=True)
    embed.add_field(name="Risk", value=format_price(signal_data["risk"]), inline=True)
    max_score = 6
    strength_pct = int(round(abs(signal_data['score']) / max_score * 100))
    embed.add_field(name="Strength", value=f"{strength_pct}%", inline=True)

    embed.add_field(name="RSI (14)", value=f"{signal_data['rsi']}", inline=True)
    embed.add_field(name="ATR %", value=f"{signal_data['atr_pct']}%", inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=True)

    reasons_text = "\n".join(f"\u2022 {r}" for r in signal_data["reasons"])
    embed.add_field(name="\U0001f4ca Analysis", value=reasons_text, inline=False)

    embed.set_image(url=BANNER_IMAGE)
    embed.set_footer(text="THE CHART BREAKERS Futures | 4H TF | LIMIT Orders Only | Not financial advice")

    return embed


def build_tp_hit_embed(signal_data, tp_level, hit_price):
    direction = signal_data["direction"]
    symbol = signal_data["symbol"]
    entry = signal_data["entry_price"]
    rrr = signal_data.get(f"rrr_tp{tp_level}", tp_level)

    if direction == "LONG":
        profit_pct = ((hit_price - entry) / entry) * 100
    else:
        profit_pct = ((entry - hit_price) / entry) * 100

    lev_profit = profit_pct * signal_data.get("leverage", 20)

    embed = discord.Embed(
        title=f"\U0001f3af TP{tp_level} HIT! | {symbol}",
        color=0x00ff00,
        timestamp=datetime.utcnow(),
    )
    embed.add_field(name="Direction", value=f"{get_direction_emoji(direction)} {direction}", inline=True)
    embed.add_field(name="Entry", value=format_price(entry), inline=True)
    embed.add_field(name=f"TP{tp_level} Price", value=format_price(hit_price), inline=True)
    embed.add_field(name="RRR", value=f"1:{rrr}", inline=True)
    embed.add_field(name="Profit", value=f"{profit_pct:.2f}%", inline=True)
    embed.add_field(name=f"Profit ({signal_data.get('leverage', 20)}x)", value=f"{lev_profit:.2f}%", inline=True)
    embed.set_image(url=BANNER_IMAGE)
    embed.set_footer(text="THE CHART BREAKERS Futures | Target Reached")
    return embed


def build_sl_hit_embed(signal_data, hit_price):
    direction = signal_data["direction"]
    symbol = signal_data["symbol"]
    entry = signal_data["entry_price"]

    if direction == "LONG":
        loss_pct = ((entry - hit_price) / entry) * 100
    else:
        loss_pct = ((hit_price - entry) / entry) * 100

    lev_loss = loss_pct * signal_data.get("leverage", 20)

    embed = discord.Embed(
        title=f"\U0001f6d1 SL HIT | {symbol}",
        color=0xff0000,
        timestamp=datetime.utcnow(),
    )
    embed.add_field(name="Direction", value=f"{get_direction_emoji(direction)} {direction}", inline=True)
    embed.add_field(name="Entry", value=format_price(entry), inline=True)
    embed.add_field(name="SL Price", value=format_price(hit_price), inline=True)
    embed.add_field(name="Loss", value=f"-{loss_pct:.2f}%", inline=True)
    embed.add_field(name=f"Loss ({signal_data.get('leverage', 20)}x)", value=f"-{lev_loss:.2f}%", inline=True)
    embed.set_image(url=BANNER_IMAGE)
    embed.set_footer(text="THE CHART BREAKERS Futures | Stop Loss Triggered")
    return embed


def build_weekly_pnl_embed(pnl_data):
    net_pnl = pnl_data["net_pnl"]
    color = 0x00ff00 if net_pnl >= 0 else 0xff0000
    pnl_emoji = "\U0001f4c8" if net_pnl >= 0 else "\U0001f4c9"

    embed = discord.Embed(
        title=f"{pnl_emoji} Weekly PNL Report",
        description=f"**{pnl_data['week_label']}**",
        color=color,
        timestamp=datetime.utcnow(),
    )

    embed.add_field(name="Starting Capital", value=f"${pnl_data['starting_capital']:.2f}", inline=True)
    embed.add_field(name="Final Balance", value=f"${pnl_data['final_balance']:.2f}", inline=True)
    embed.add_field(name="Net PNL", value=f"{'+'if net_pnl>=0 else ''}${net_pnl:.2f}", inline=True)

    embed.add_field(name="Total Trades", value=str(pnl_data["total_trades"]), inline=True)
    embed.add_field(name="Wins", value=f"\U0001f7e2 {pnl_data['wins']}", inline=True)
    embed.add_field(name="Losses", value=f"\U0001f534 {pnl_data['losses']}", inline=True)

    embed.add_field(name="Win Rate", value=f"{pnl_data['win_rate']:.1f}%", inline=True)
    embed.add_field(name="TP1 Hits", value=str(pnl_data["tp1_hits"]), inline=True)
    embed.add_field(name="TP2 Hits", value=str(pnl_data["tp2_hits"]), inline=True)

    embed.add_field(name="TP3 Hits", value=str(pnl_data["tp3_hits"]), inline=True)
    embed.add_field(name="SL Hits", value=str(pnl_data["sl_hits"]), inline=True)
    embed.add_field(name="Still Active", value=str(pnl_data["still_active"]), inline=True)

    embed.add_field(name="Total Profit", value=f"+${pnl_data['total_profit']:.2f}", inline=True)
    embed.add_field(name="Total Loss", value=f"-${pnl_data['total_loss']:.2f}", inline=True)
    embed.add_field(name="ROI", value=f"{'+'if net_pnl>=0 else ''}{pnl_data['roi']:.1f}%", inline=True)

    if pnl_data.get("trade_details"):
        details = pnl_data["trade_details"][:15]
        details_text = "\n".join(details)
        embed.add_field(name="\U0001f4cb Trade Breakdown", value=details_text, inline=False)

    embed.set_image(url=BANNER_IMAGE)
    embed.set_footer(text="THE CHART BREAKERS Futures | Weekly Summary | $100 Simulated Capital")
    return embed


def build_public_signal_embed(signal_data):
    direction = signal_data["direction"]
    color = 0x00ff00 if direction == "LONG" else 0xff0000

    title = f"{get_strength_label(signal_data['signal_strength'], direction)} | {signal_data['symbol']}"

    embed = discord.Embed(
        title=title,
        color=color,
        timestamp=datetime.utcnow(),
    )

    embed.add_field(name="Entry (LIMIT)", value=format_price(signal_data["entry_price"]), inline=True)
    embed.add_field(name="Current Price", value=format_price(signal_data["current_price"]), inline=True)
    embed.add_field(name="Leverage", value=f"{signal_data['leverage']}x", inline=True)

    embed.add_field(
        name=f"\U0001f3af TP1 (1:{signal_data['rrr_tp1']})",
        value=format_price(signal_data["tp1"]),
        inline=True
    )
    embed.add_field(
        name=f"\U0001f3af TP2 (1:{signal_data['rrr_tp2']})",
        value=format_price(signal_data["tp2"]),
        inline=True
    )
    embed.add_field(
        name=f"\U0001f3af TP3 (1:{signal_data['rrr_tp3']})",
        value=format_price(signal_data["tp3"]),
        inline=True
    )

    embed.add_field(name="\U0001f6d1 Stop Loss", value=format_price(signal_data["sl"]), inline=True)
    embed.add_field(name="Risk", value=format_price(signal_data["risk"]), inline=True)
    max_score = 6
    strength_pct = int(round(abs(signal_data['score']) / max_score * 100))
    embed.add_field(name="Strength", value=f"{strength_pct}%", inline=True)

    embed.add_field(name="RSI (14)", value=f"{signal_data['rsi']}", inline=True)
    embed.add_field(name="ATR %", value=f"{signal_data['atr_pct']}%", inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=True)

    embed.set_image(url=BANNER_IMAGE)
    embed.set_footer(text="THE CHART BREAKERS Futures | 4H TF | LIMIT Orders Only | Not financial advice")

    return embed


def build_scan_summary_embed(total_scanned, signals_found, pairs_list):
    embed = discord.Embed(
        title="\U0001f50d Scan Complete",
        color=0x3498db,
        timestamp=datetime.utcnow(),
    )
    embed.add_field(name="Pairs Scanned", value=str(total_scanned), inline=True)
    embed.add_field(name="Signals Found", value=str(signals_found), inline=True)

    if pairs_list:
        pairs_text = ", ".join(pairs_list[:10])
        if len(pairs_list) > 10:
            pairs_text += f" +{len(pairs_list) - 10} more"
        embed.add_field(name="Signal Pairs", value=pairs_text, inline=False)

    embed.set_image(url=BANNER_IMAGE)
    return embed
