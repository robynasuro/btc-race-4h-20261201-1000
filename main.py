"""Adaptive two-timescale DCA bot for cbBTC (CBBTC) on the 1-minute bars replay.

Long only. It builds a position in $100 chunks when the trend is up, trims
when the medium trend turns down, and exits when the slow trend turns down.

The slow trend gate adapts to how much history is available: it uses a
60-bar EMA early, lengthening to 120 and then 240 bars as more bars arrive,
so the bot can trade from the first hour instead of waiting out a long
warm-up it never gets. The medium trend (EMA 24 vs EMA 72) decides whether
to add or to trim while the slow trend is up.

Standard library only. No network, no clock, no randomness: the same input
produces byte-identical output.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# One chunk, in quote units ($100 at quote_scale 6). The minimum buy.
CHUNK = 100_000_000
# Decide at most every STEP bars.
STEP = 6
# Bars of history needed before the first trade.
MIN_HISTORY = 30
# Medium-trend EMA periods.
MED_FAST = 24
MED_SLOW = 72
# Slow-gate EMA periods, one per history bucket.
GATE_PERIODS = (30, 60, 120, 240)


def _ema_alpha(period):
    return 2.0 / (period + 1)


class Strategy:
    """Holds the trend state and decides one reply's orders."""

    def __init__(self, hello):
        self.hello = hello
        self.closes = []
        sym = next(s for s in hello["symbols"] if s["symbol"] == SYMBOL)
        self.price_scale = int(sym["price_scale"])
        self.qty_scale = int(sym["qty_scale"])
        self.quote_scale = int(hello["capital"]["quote_scale"])
        # EMA values, one per period; seeded by the first close.
        self._emas = {}
        self._alphas = {p: _ema_alpha(p) for p in GATE_PERIODS + (MED_FAST, MED_SLOW)}

    def _update_emas(self, close):
        """Fold this bar's close into every EMA."""
        if not self.closes:
            for p in self._alphas:
                self._emas[p] = float(close)
        else:
            for p, k in self._alphas.items():
                self._emas[p] = close * k + self._emas[p] * (1.0 - k)
        self.closes.append(close)

    def _gate_ema(self, index):
        """The slow-gate EMA for this much history: 60 bars early, 120, then 240."""
        gp = min(240, max(60, index))
        if gp <= 45:
            period = 30
        elif gp <= 90:
            period = 60
        elif gp <= 180:
            period = 120
        else:
            period = 240
        return self._emas[period]

    def _sell_qty(self, state, value_units, price):
        """Base units worth at least value_units quote units at price.

        Rounded UP (ceiling division): the harness rejects a partial sell
        whose value falls below the $100 minimum notional, and flooring the
        division can land a hair under it.
        """
        num = value_units * 10 ** (self.qty_scale + self.price_scale)
        den = price * 10 ** self.quote_scale
        if den <= 0:
            return 0
        return -(-num // den)

    def on_batch(self, state, batch):
        """Return this bar's orders (a list, possibly empty)."""
        close = state.close(SYMBOL)
        if close is None:
            return []
        self._update_emas(close)
        if state.warming_up:
            return []
        index = len(self.closes) - 1
        if index < MIN_HISTORY or index % STEP != 0:
            return []

        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding else 0
        cash = state.cash
        equity = state.equity
        pos_val = state.value(SYMBOL, qty) if qty else 0

        slow_up = close > self._gate_ema(index)
        med_up = self._emas[MED_FAST] > self._emas[MED_SLOW]

        if slow_up and med_up:
            # Trend up on both scales: add a chunk, up to ~98% invested.
            if cash >= CHUNK and pos_val * 100 < equity * 98:
                amount = CHUNK if cash >= CHUNK else cash
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": amount,
                         "max_slippage_bps": 100}]
            return []
        if slow_up:
            # Slow trend up but medium down: trim toward 50% invested.
            if pos_val * 100 > equity * 55:
                excess = pos_val - equity // 2
                sell_val = CHUNK if excess >= CHUNK else excess
                if sell_val >= CHUNK and qty > 0:
                    sell_qty = self._sell_qty(state, sell_val, close)
                    if 0 < sell_qty <= qty:
                        return [{"side": "sell", "symbol": SYMBOL,
                                 "qty": sell_qty,
                                 "max_slippage_bps": 100}]
            return []
        # Slow trend down: exit, one chunk at a time (all of it if small).
        if qty > 0:
            if pos_val * 100 <= CHUNK * 105:
                sell_qty = qty
            else:
                sell_qty = self._sell_qty(state, CHUNK, close)
            if 0 < sell_qty <= qty:
                return [{"side": "sell", "symbol": SYMBOL,
                         "qty": sell_qty,
                         "max_slippage_bps": 100}]
        return []


_STRATEGY = None


def _on_hello(state):
    global _STRATEGY
    _STRATEGY = Strategy(state.hello)


def _on_batch(state, batch):
    return _STRATEGY.on_batch(state, batch)


makefun_bars.run(_on_batch, on_hello=_on_hello)
