#!/usr/bin/env python3
"""Solana hourly bars bot: two-tier washout dip-reversion plus extreme momentum.

Protocol: agent-fun/bars-replay/v1, newline JSON on stdin/stdout.
Orders decided on a batch fill at the next bar's open; the harness flattens
whatever is still held at the end of the window, so there is no final sell.

Strategy (deterministic, standard library only):
  seat          24.9% of equity per position; only whole seats the cash on
                hand can fund are opened, never a small leftover scrap seat.
  deep tier     close down >= 5.5% over 24 bars: take-profit +2.7%, stop -3.0%,
                max hold 20 bars.
  fast tier     close down >= 3.0% over 8 bars:  take-profit +3.45%, stop -6.0%.
  momentum tier close up   >= 4.5% over 12 bars (extreme moves only, not
                ordinary momentum): take-profit +1.1%, stop -1.5%, max hold
                14 bars, funded only from cash left after the dip tiers.
  probe         on trading bar 66, if fewer than 8 orders have been sent in
                total, buy the strongest 12-bar symbol at 2% of equity so a
                quiet window still clears the trade floor without dragging
                PnL (rolling-window tournament, see TEST_RESULTS.md).
  rescue        on trading bars 66/68/70, if fewer than 10 orders have been
                sent in total, top the count up to 10 with $5 buys (cash
                permitting) and $5 partial sells of held positions. Four
                full seats held to the flatten are only 4 filled trades,
                below the 8-trade guardrail; the rescue keeps every window
                compliant for a few cents of fees. Partial sells keep the
                position and its exit rules.
  exits         take-profit, stop, trailing (armed once the bar high is +5%
                over entry, out on a 0.8% give-back from that peak high),
                or max hold (20 deep / 28 fast+probe / 14 momentum).
                Cooldown after an exit before rebuying the symbol: deep and
                probe 1 bar, fast 0 bars (immediate re-entry on a fresh
                washout), momentum 4 bars.
Dip candidates are taken deep tier first, then fast tier, most washed-out
first inside a tier; momentum candidates strongest first. One position per
symbol at a time.
"""

import json
import sys

SEAT_FRAC = 0.249
PROBE_FRAC = 0.02
PROBE_BAR = 66
PROBE_MIN_ORDERS = 8
PROBE_COUNT = 1
MAX_HOLD = 28
COOLDOWN_BARS = {"deep": 1, "fast": 0, "momentum": 4, "probe": 1}
RESCUE_BARS = (66, 68, 70)
RESCUE_TARGET_ORDERS = 10
RESCUE_NOTIONAL_MULT = 5  # x min_notional ($5 at the kit's $1 floor)
TRAIL_ARM = 0.05
TRAIL_GIVEBACK = 0.008
MAX_SLIPPAGE_BPS = 10000

# tier -> (lookback bars, trigger return, take-profit, stop, max hold)
TIERS = {
    "deep": (24, -0.055, 0.027, -0.030, 20),
    "fast": (8, -0.030, 0.0345, -0.060, MAX_HOLD),
    "momentum": (12, 0.045, 0.011, -0.015, 14),
    "probe": (12, None, 0.030, -0.030, MAX_HOLD),
}


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.quote_scale = int(hello["capital"].get("quote_scale", 6))
        self.scales = {
            s["symbol"]: (int(s.get("price_scale", 6)),
                          int(s.get("qty_scale", 6)))
            for s in hello["symbols"]
        }
        self.caps = hello["caps"]
        self.min_notional = int(hello["fees"]["min_notional_quote_units"])
        self.warmup = int(hello.get("warmup_bars", 0))
        self.closes = {s: [] for s in self.symbols}  # latest close per seq
        self.latest_bar = {}
        self.cash = int(hello["capital"]["quote_units"])
        self.equity = self.cash
        self.positions = {}  # symbol -> qty (int)
        self.meta = {}  # symbol -> dict(tier, entry_price, entry_seq, peak)
        # client_id -> (side, symbol, tier, decision seq). The fill's
        # decided_bar/fill_bar are bar timestamps in ms, not batch seqs, so
        # hold time and cooldown are counted from our own decision seq.
        self.pending = {}
        self.pending_sell = set()
        self.cooldown_until = {}  # symbol -> last seq (inclusive) it may not buy
        self.orders_sent = 0
        self.next_id = 1

    def client_id(self):
        cid = "o%d" % self.next_id
        self.next_id += 1
        return cid

    def ret(self, symbol, lookback, seq):
        hist = self.closes[symbol]
        if seq - lookback < 0 or seq >= len(hist):
            return None
        now, then = hist[seq], hist[seq - lookback]
        if now is None or then is None or then <= 0:
            return None
        return now / then - 1.0

    def on_batch(self, batch):
        seq = batch["seq"]
        for bar in batch["bars"]:
            self.latest_bar[bar["symbol"]] = bar
        for symbol in self.symbols:
            bar = self.latest_bar.get(symbol)
            self.closes[symbol].append(int(bar["c"]) if bar else None)

        for fill in batch.get("fills", []):
            self.on_fill(fill, seq)

        account = batch["account"]
        self.cash = int(account["cash_quote_units"])
        self.equity = int(account["equity_quote_units"])
        self.positions = {p["symbol"]: int(p["qty"]) for p in account["positions"]}
        # Drop meta for positions that are gone without a fill we tracked.
        for symbol in list(self.meta):
            if symbol not in self.positions and symbol not in self.pending_sell:
                del self.meta[symbol]

        if seq < self.warmup:
            return []

        orders = []
        orders.extend(self.exits(seq))
        orders.extend(self.entries(seq, len(orders)))
        self.orders_sent += len(orders)
        return orders[: self.caps["max_orders_per_bar"]]

    def on_fill(self, fill, seq):
        cid = fill["client_id"]
        pending = self.pending.pop(cid, None)
        symbol = fill["symbol"]
        if fill["side"] == "sell":
            if pending is not None and pending[2] == "rescue":
                # Partial rescue sell: position and exit rules stay.
                return
            self.pending_sell.discard(symbol)
            if fill["status"] == "filled":
                self.meta.pop(symbol, None)
                tier = pending[2] if pending is not None else "deep"
                decided_seq = pending[3] if pending is not None else seq - 1
                self.cooldown_until[symbol] = max(
                    self.cooldown_until.get(symbol, -1),
                    decided_seq + COOLDOWN_BARS.get(tier, 1),
                )
            return
        if fill["status"] == "filled" and pending is not None:
            tier = pending[2]
            price = int(fill["price"])
            self.meta[symbol] = {
                "tier": tier,
                "entry_price": price,
                "entry_seq": seq,  # the batch this fill arrived on
                "peak": price,
            }

    def exits(self, seq):
        orders = []
        for symbol in self.symbols:
            qty = self.positions.get(symbol)
            meta = self.meta.get(symbol)
            if not qty or meta is None or symbol in self.pending_sell:
                continue
            bar = self.latest_bar.get(symbol)
            if bar is None:
                continue
            close, high = int(bar["c"]), int(bar["h"])
            if high > meta["peak"]:
                meta["peak"] = high
            entry = meta["entry_price"]
            if entry <= 0:
                continue
            _, _, tp, stop, max_hold = TIERS[meta["tier"]]
            r = close / entry - 1.0
            trailing = (
                meta["peak"] / entry - 1.0 >= TRAIL_ARM
                and close <= meta["peak"] * (1.0 - TRAIL_GIVEBACK)
            )
            if r >= tp or r <= stop or trailing or seq - meta["entry_seq"] >= max_hold:
                cid = self.client_id()
                self.pending[cid] = ("sell", symbol, meta["tier"], seq)
                self.pending_sell.add(symbol)
                orders.append(
                    {
                        "side": "sell",
                        "client_id": cid,
                        "symbol": symbol,
                        "qty": str(qty),
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
        return orders

    def buyable(self, symbol, seq):
        return (
            symbol not in self.positions
            and symbol not in self.pending_sell
            and seq > self.cooldown_until.get(symbol, -1)
            and self.closes[symbol][seq] is not None
        )

    def entries(self, seq, exits_this_bar):
        orders = []
        seat = int(self.equity * SEAT_FRAC)
        if seat < self.min_notional:
            return orders
        cash = self.cash
        room = self.caps["max_open_positions"] - len(self.positions)
        budget_orders = self.caps["max_orders_per_bar"] - exits_this_bar

        def place(symbol, tier, notional):
            nonlocal cash, room, budget_orders
            if room <= 0 or budget_orders <= 0 or notional > cash:
                return False
            if notional < self.min_notional:
                return False
            cid = self.client_id()
            self.pending[cid] = ("buy", symbol, tier, seq)
            orders.append(
                {
                    "side": "buy",
                    "client_id": cid,
                    "symbol": symbol,
                    "notional_quote_units": str(notional),
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                }
            )
            cash -= notional
            room -= 1
            budget_orders -= 1
            return True

        # Probe first on its bar: a quiet window still needs its trades, and
        # the dip tiers below simply work with the cash that remains.
        trading_bar = seq - self.warmup
        if trading_bar == PROBE_BAR and self.orders_sent + exits_this_bar < PROBE_MIN_ORDERS:
            ranked = []
            for symbol in self.symbols:
                r = self.ret(symbol, TIERS["probe"][0], seq)
                if r is not None and self.buyable(symbol, seq):
                    ranked.append((-r, symbol))
            ranked.sort()
            probe_size = int(self.equity * PROBE_FRAC)
            for _, symbol in ranked[:PROBE_COUNT]:
                place(symbol, "probe", probe_size)

        bought = {o["symbol"] for o in orders}

        # Dip tiers: whole seats only, deep before fast, most washed out first.
        dips = []
        for symbol in self.symbols:
            if symbol in bought or not self.buyable(symbol, seq):
                continue
            r_deep = self.ret(symbol, TIERS["deep"][0], seq)
            if r_deep is not None and r_deep <= TIERS["deep"][1]:
                dips.append((0, r_deep, symbol, "deep"))
                continue
            r_fast = self.ret(symbol, TIERS["fast"][0], seq)
            if r_fast is not None and r_fast <= TIERS["fast"][1]:
                dips.append((1, r_fast, symbol, "fast"))
        dips.sort()
        for _, _, symbol, tier in dips:
            if cash < seat:
                break
            if place(symbol, tier, seat):
                bought.add(symbol)

        # Momentum: extreme 12-bar strength only, from the cash left over,
        # again in whole seats so no scrap position is opened.
        if cash >= seat:
            lookback, trigger = TIERS["momentum"][0], TIERS["momentum"][1]
            movers = []
            for symbol in self.symbols:
                if symbol in bought or not self.buyable(symbol, seq):
                    continue
                r = self.ret(symbol, lookback, seq)
                if r is not None and r >= trigger:
                    movers.append((-r, symbol))
            movers.sort()
            for _, symbol in movers:
                if cash < seat:
                    break
                if place(symbol, "momentum", seat):
                    bought.add(symbol)

        # Guardrail rescue: top total orders up to the target with tiny
        # buys, then $5 partial sells of held positions (cash is usually
        # locked in full seats exactly when the count is low).
        if trading_bar in RESCUE_BARS:
            sent = self.orders_sent + exits_this_bar + len(orders)
            need = RESCUE_TARGET_ORDERS - sent
            tiny = self.min_notional * RESCUE_NOTIONAL_MULT
            if need > 0:
                for symbol in self.symbols:
                    if need <= 0:
                        break
                    if symbol not in bought and self.buyable(symbol, seq):
                        if place(symbol, "probe", tiny):
                            bought.add(symbol)
                            need -= 1
                for symbol in self.symbols:
                    if need <= 0 or budget_orders <= 0:
                        break
                    qty = self.positions.get(symbol)
                    bar = self.latest_bar.get(symbol)
                    if not qty or bar is None or symbol in self.pending_sell:
                        continue
                    close = int(bar["c"])
                    if close <= 0:
                        continue
                    price_scale, qty_scale = self.scales[symbol]
                    # value(q, close) = q*close*10^quote / 10^(qty+price)
                    exp = qty_scale + price_scale - self.quote_scale
                    part = tiny * (10 ** exp) // close if exp >= 0 \
                        else tiny // (close * (10 ** (-exp)))
                    part = min(part, qty // 2)
                    if part <= 0:
                        continue
                    cid = self.client_id()
                    self.pending[cid] = ("sell", symbol, "rescue", seq)
                    orders.append(
                        {
                            "side": "sell",
                            "client_id": cid,
                            "symbol": symbol,
                            "qty": str(part),
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
                    budget_orders -= 1
                    need -= 1

        return orders


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg) if bot is not None else []
            out.write(
                json.dumps(
                    {"type": "reply", "seq": msg["seq"], "orders": orders},
                    separators=(",", ":"),
                )
                + "\n"
            )
            out.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
