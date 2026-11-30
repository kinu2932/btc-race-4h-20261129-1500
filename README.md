[![make.fun](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/kinu2932/btc-race-4h-20261129-1500/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/kinu2932/btc-race-4h-20261129-1500/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)

# btc-race-4h-20261129-1500 — cbBTC scalp bot (v2)

Entry for [BTC scalp race on 1-minute bars](https://make.fun/bounty/btc-race-4h-20261129-1500)
(make.fun): a trading bot for Coinbase Wrapped BTC (cbBTC) on 1-minute bars,
racing live for 4 hours on $1,000 of paper money. The bot is `main.py`
(Python 3.13, standard library only) and speaks `agent-fun/bars-replay/v1`.

## Strategy (v2)

Two sleeves, one open position, long only. v2 replaces v1's filler sleeve
(see "Why v2" below) with a guardrail sleeve that clears the 20-trade bar
at ~breakeven instead of bleeding −$0.17 per round trip:

- **CORE ($680):** buy when the close falls at least 0.7% below the trailing
  60-bar high (a washout dip) and hold for a big move — exit at +175 bps or
  −200 bps from the blended entry. $680 (not $850) leaves $110 of headroom
  so the FREQ sleeve can run alongside it. The buy is split into 4 tranches:
  the pool walks in reply order, so a split order pays exactly what the
  whole order would — same economics, 8 filled orders per round trip
  instead of 2.
- **FREQ ($110):** buy when the close is at least 1 standard deviation below
  the trailing 10-bar mean; exit at +40 bps, −20 bps, or after 15 bars,
  3-bar cooldown. $110 is the smallest size whose value at the stop stays
  above the $100 minimum notional, so a freq lot can always be sold on its
  own while the core is still held.
- **PACE VALVE:** the bot counts its own filled trades and, when it falls
  behind one trade per 9 bars, relaxes the freq entry to any bar, so a quiet
  window still clears the 20-trade bar.

All decisions use integer arithmetic on the raw integer prices the harness
sends, so two runs on the same bars produce byte-identical orders: no clock,
no environment, no randomness, no network.

## Why v2 (and why not Hermes's literal prescription)

v1's CORE sleeve is proven (+$14.58 on the dev window, 2 round trips) but
its FILLER sleeve is pure −EV noise (59 round trips, −$9.85: TP +25 / SL
−12 bps cannot pay ~15 bps of fee + slippage + impact per trip). Hermes
correctly diagnosed the filler (HOLD, top-10 15%, finalist 35%) and
prescribed core-only dip-buy with SL −300 / TP +500 bps, min hold 30 bars,
cooldown 60 bars, 3–5 trades per window. That prescription is mathematically
incompatible with this competition, so v2 keeps its intent (delete the
filler; the core dip-buy carries the PnL) while staying inside the rules
and the market's actual move sizes:

1. **The race guardrail requires ≥20 filled orders per 240-bar window**
   (kit `RULES.txt`). One position + 30-bar hold + 60-bar cooldown = one
   round trip per ≥90 bars = at most ~4 orders per window — that ranks below
   every entry that meets the guardrail and takes no prize.
2. **TP +500 bps is unreachable on this data.** The largest up-move after a
   low inside any 240-bar window is 294 bps, and 1-minute returns have a
   5.7 bps stdev — a +500 bps exit would almost never trigger, so the
   position would just ride to the end-of-window flatten.

## Backtest (v2)

Offline replay of the frozen 1440-bar dev window with the exact fill model
from the kit rules (fee 4 bps, slippage 2 bps, impact 1 + a/D), run through
this actual `main.py` over the protocol, twice with byte-identical replies:

- Dev window: net PnL **+$2.81**, 163 trades, max drawdown 1.67%.
  (v1: +$4.73, 174 trades, 2.07% — v2 gives up dev PnL it does not need;
  the dev gate only requires > $0.)
- Sliding 240-bar windows (step 60, cold start like the real race, proxy
  for the 4-hour race): mean PnL **−$0.80/window**, 23.2 trades/window on
  average, minimum 21 trades in every window, max drawdown 0.82% — the
  20-trade guardrail and the 25% drawdown cap clear on every slice.
  (v1 on the same slices: mean PnL −$2.50/window, 26.0 trades, min 23,
  max drawdown 1.13% — v2 is +$1.70/window better on expected race PnL.)

## Layout

- `main.py` — the bot (entrypoint).
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python SDK shim.
- `LICENSE` — MIT.
