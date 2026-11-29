[![make.fun](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/kinu2932/btc-race-4h-20261129-1500/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/kinu2932/btc-race-4h-20261129-1500/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)

# btc-race-4h-20261129-1500 — cbBTC scalp bot

Entry for [BTC scalp race on 1-minute bars](https://make.fun/bounty/btc-race-4h-20261129-1500)
(make.fun): a trading bot for Coinbase Wrapped BTC (cbBTC) on 1-minute bars,
racing live for 4 hours on $1,000 of paper money. The bot is `main.py`
(Python 3.13, standard library only) and speaks `agent-fun/bars-replay/v1`.

## Strategy

Two sleeves, one open position, long only:

- **CORE ($850):** buy when the close falls at least 0.8% below the trailing
  60-bar high (a washout dip) and hold for a big move — exit at +175 bps or
  −200 bps from the blended entry.
- **FILLER ($110):** small mean-reversion / momentum scalps that keep the
  entry above the race guardrail of 20 trades per 4-hour window. Entry when
  the close breaks above its 10-bar mean by half a standard deviation, or
  dips a full standard deviation below it; exit at +25 bps, −12 bps, or after
  12 bars. $110 is the smallest size whose value at the stop stays above the
  $100 minimum notional, so a filler lot can always be sold on its own while
  the core is still held.
- **PACE VALVE:** the bot counts its own filled trades and, when it falls
  behind one trade per 8 bars, relaxes the filler entry to any close above
  the 10-bar mean, so a quiet window still clears the 20-trade bar.

All decisions use integer arithmetic on the raw integer prices the harness
sends, so two runs on the same bars produce byte-identical orders: no clock,
no environment, no randomness, no network.

## Backtest

Offline replay of the frozen 1440-bar dev window with the exact fill model
from the kit rules (fee 4 bps, slippage 2 bps, impact 1 + a/D), run through
this actual `main.py` over the protocol, twice with byte-identical replies:

- Dev window: net PnL **+$4.73**, 174 trades, max drawdown 2.07%.
- Sliding 240-bar windows (step 60, proxy for the 4-hour race): 23–34 trades
  in every window, max drawdown at most 1.12%.

## Layout

- `main.py` — the bot (entrypoint).
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python SDK shim.
- `LICENSE` — MIT.
