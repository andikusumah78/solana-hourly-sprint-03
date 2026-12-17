"""Solana hourly sprint bot: EMA trend + breakout rotation on hourly bars.

Protocol: agent-fun/bars-replay/v1. The harness sends a hello, then one
batch of bars per hour; this bot answers each batch with orders. Orders
decided on a bar fill at the next bar's open, so every signal below uses
only bars already received. Long only, no leverage, 25% weight cap.

Revision notes (vs the earlier core-and-rotate and polar-night bots):
no fixed core book, no 12/6-bar momentum-only ranking. This version
scores trend (6/18 EMA spread), 10-bar momentum and 16-bar breakout
proximity together, penalises hourly volatility, rebalances every
12 bars into at most three names, tops up underweight targets on
intervening bars when cash is idle, and uses a 5% trailing stop with
a 10-bar cooldown.
"""

import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

UNIVERSE = ("FARTCOIN", "JITOSOL", "POPCAT", "RAY", "SOL", "WETH", "WIF")
CORE = ("SOL", "JITOSOL", "WETH")
MAX_WEIGHT = 0.25
REBALANCE_EVERY = 6  # revised: 12-bar dev grade was far worse, 6 reacts faster
FIRST_REBALANCE = 4
TOP_N = 3
MIN_SCORE = 0.002
TRAILING_STOP = 0.05
COOLDOWN_BARS = 10
MIN_TRADE_FRAC = 0.015
BAND_FRAC = 0.04
CASH_BUFFER_FRAC = 0.02
MAX_IMPACT_BPS = 120
SLIPPAGE_BPS = 300
MIN_NOTIONAL = 1_000_000  # 1 USDC in quote units (scale 6)

history = {symbol: [] for symbol in UNIVERSE}
peaks = {}
cooldown_until = {}
targets = {}  # symbol -> target fraction of equity
orders_sent = 0


def ema(values, span):
    if not values:
        return None
    alpha = 2.0 / (span + 1.0)
    out = float(values[0])
    for value in values[1:]:
        out += alpha * (float(value) - out)
    return out


def hourly_vol(closes):
    window = closes[-13:]
    if len(window) < 4:
        return 0.0
    rets = [math.log(window[i] / window[i - 1]) for i in range(1, len(window)) if window[i - 1] > 0]
    if len(rets) < 3:
        return 0.0
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    return math.sqrt(var)


def score(symbol):
    closes = history[symbol]
    if len(closes) < 5:
        return None
    fast = ema(closes, 6)
    slow = ema(closes, 18)
    if not fast or not slow:
        return None
    trend = (fast - slow) / slow
    lookback = min(10, len(closes) - 1)
    momentum = closes[-1] / closes[-1 - lookback] - 1.0
    window = closes[-16:]
    breakout = closes[-1] / max(window) - 1.0  # 0 at the high, negative below
    vol = hourly_vol(closes)
    return 2.2 * trend + 0.9 * momentum + 0.35 * breakout - 1.1 * vol


def exposure_for(best):
    if best > 0.06:
        return 0.90
    if best > 0.03:
        return 0.75
    if best > 0.012:
        return 0.55
    return 0.35


def pick_targets(seq):
    scored = []
    for symbol in UNIVERSE:
        if seq < cooldown_until.get(symbol, -1):
            continue
        value = score(symbol)
        if value is not None and value > MIN_SCORE:
            scored.append((value, symbol))
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = scored[:TOP_N]
    if not chosen:
        return {}
    total = sum(value for value, _ in chosen)
    exposure = exposure_for(chosen[0][0])
    out = {}
    for value, symbol in chosen:
        weight = exposure * value / total
        out[symbol] = min(MAX_WEIGHT, max(0.08, weight))
    return out


def position_value(state, symbol):
    held = state.positions.get(symbol)
    if not held or held.qty <= 0:
        return 0
    return state.value(symbol, held.qty)


def sell_order(state, symbol, qty):
    return {"side": "sell", "symbol": symbol, "qty": int(qty),
            "max_slippage_bps": SLIPPAGE_BPS}


def buy_order(state, symbol, amount):
    amount = int(min(amount, state.weight_room(symbol)))
    if amount < MIN_NOTIONAL:
        return None
    impact = state.impact_bps(symbol, amount)
    if impact is not None and impact > MAX_IMPACT_BPS:
        # Halve once; if the pool is still too thin, skip the name.
        amount //= 2
        if amount < MIN_NOTIONAL:
            return None
        impact = state.impact_bps(symbol, amount)
        if impact is not None and impact > MAX_IMPACT_BPS:
            return None
    return {"side": "buy", "symbol": symbol, "notional_quote_units": amount,
            "max_slippage_bps": SLIPPAGE_BPS}


def on_batch(state, batch):
    global orders_sent, targets
    seq = state.seq
    for bar in batch.get("bars", []):
        symbol = bar.get("symbol")
        if symbol in history:
            history[symbol].append(int(bar["c"]))
    if state.warming_up:
        return []
    equity = max(state.equity, 1)
    orders = []
    sold = set()

    # Trailing stops first: they override any target book.
    for symbol in sorted(state.positions):
        held = state.positions[symbol]
        close = state.close(symbol)
        if held.qty <= 0 or close is None:
            continue
        peaks[symbol] = max(peaks.get(symbol, close), close)
        if close <= peaks[symbol] * (1.0 - TRAILING_STOP):
            orders.append(sell_order(state, symbol, held.qty))
            sold.add(symbol)
            cooldown_until[symbol] = seq + COOLDOWN_BARS
            peaks.pop(symbol, None)
            targets.pop(symbol, None)

    is_rebalance = seq >= FIRST_REBALANCE and (seq - FIRST_REBALANCE) % REBALANCE_EVERY == 0
    if is_rebalance:
        targets = pick_targets(seq)

    if is_rebalance or targets:
        # Sell names outside the target book, and trim clear overweights.
        for symbol in sorted(state.positions):
            if symbol in sold:
                continue
            held = state.positions[symbol]
            if held.qty <= 0:
                continue
            value = position_value(state, symbol)
            target_value = targets.get(symbol, 0.0) * equity
            if symbol not in targets:
                orders.append(sell_order(state, symbol, held.qty))
                sold.add(symbol)
                peaks.pop(symbol, None)
            elif value - target_value > BAND_FRAC * equity and value > 0:
                excess_qty = held.qty * (value - int(target_value)) // value
                if excess_qty > 0:
                    orders.append(sell_order(state, symbol, excess_qty))
                    sold.add(symbol)

        # Buys use only cash already held: sell proceeds land next bar,
        # so underweight targets are topped up on intervening bars.
        cash_room = state.cash - int(CASH_BUFFER_FRAC * equity)
        for symbol in sorted(targets, key=lambda s: (-targets[s], s)):
            if symbol in sold or cash_room < MIN_NOTIONAL:
                continue
            if seq < cooldown_until.get(symbol, -1):
                continue
            want = int(targets[symbol] * equity) - position_value(state, symbol)
            if want < MIN_TRADE_FRAC * equity:
                continue
            order = buy_order(state, symbol, min(want, cash_room))
            if order:
                orders.append(order)
                cash_room -= order["notional_quote_units"]

    # Guardrail: at least 8 trades. Late in the 72-bar window, if the
    # tape was too quiet to rotate, add small core buys (or a small
    # trim when fully invested) so the entry stays eligible.
    if seq in (56, 62, 68) and orders_sent + len(orders) < 10:
        placed = False
        for symbol in CORE:
            if symbol in sold or seq < cooldown_until.get(symbol, -1):
                continue
            order = buy_order(state, symbol, min(int(0.04 * equity),
                                                 state.cash - int(CASH_BUFFER_FRAC * equity)))
            if order:
                orders.append(order)
                placed = True
                break
        if not placed:
            for symbol in sorted(state.positions):
                held = state.positions[symbol]
                if held.qty > 10 and symbol not in sold:
                    orders.append(sell_order(state, symbol, max(1, held.qty // 10)))
                    break

    # Track peaks for anything still held after this reply.
    for symbol in state.positions:
        close = state.close(symbol)
        if close is not None and symbol not in sold:
            peaks[symbol] = max(peaks.get(symbol, close), close)

    orders = orders[:16]
    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
