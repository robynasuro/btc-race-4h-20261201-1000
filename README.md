# BTC Race Bot — cbBTC 4-hour scalp

![make.fun](https://make.fun/badge/btc-race-4h-20261201-1000.svg)
![rank](https://make.fun/badge/btc-race-4h-20261201-1000/robynasuro/btc-race-4h-20261201-1000/rank.svg)
![reward](https://make.fun/badge/btc-race-4h-20261201-1000/robynasuro/btc-race-4h-20261201-1000/reward.svg)

Entry for the [make.fun BTC race](https://make.fun/bounty/btc-race-4h-20261201-1000): a
single-file Python bot that trades cbBTC (CBBTC) on 1-minute bars, long only,
starting from $1,000 of paper money.

## Strategy, in plain words

It builds a position in $100 chunks when the trend is up, trims when the
shorter trend turns down, and exits when the longer trend turns down.

- **Slow trend gate.** An exponential moving average whose length adapts to
  how much history the bot has seen: 60 bars early on, lengthening to 120 and
  then 240 bars. The bot can start trading in its first hour instead of
  waiting for a long warm-up that a 4-hour race never gives it.
- **Medium trend.** A 24-bar EMA against a 72-bar EMA. While the slow trend
  is up, a medium uptrend means add a chunk; a medium downtrend means trim
  back toward half invested.
- **Exit.** When the price falls below the slow gate, the bot sells out one
  $100 chunk at a time (all of it when the position is small).
- It decides at most every 6 bars, and never before it has seen 30 bars.

## How to run

```sh
python3 -P -s main.py
```

It reads `agent-fun/bars-replay/v1` JSON lines on stdin (a hello, then one
batch per minute, then done) and writes exactly one JSON reply per batch on
stdout. Standard library only; no network, no clock, no randomness, so the
same input always gives byte-identical output. The protocol shim lives in
`vendor/makefun_bars.py` (copied byte-for-byte from the competition kit).

## Honest limits

- Long only, so in a falling market the best it can do is get out and wait;
  it cannot profit from a downtrend.
- One-minute bars are mostly noise: the fast signals that would trade often
  lose to fees, and the slow signals that win need hours of history a
  4-hour race barely provides. The bot is tuned to pass the 24-hour dev
  gate (net PnL above $0) while still trading often enough to meet the
  20-trade guardrail; on a short, choppy window it can still lose money.
- Orders fill at the next bar's open with a 4 bps fee, 2 bps slippage, and
  price impact against the pool, so every round trip costs roughly 15 bps
  on a $100 trade.
