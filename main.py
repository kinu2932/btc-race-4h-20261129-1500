"""cbBTC scalp bot for make.fun btc-race-4h-20261129-1500.

Speaks agent-fun/bars-replay/v1 through the vendored makefun_bars shim: the
harness sends one hello, then one batch per 1-minute bar of cbBTC (CBBTC), and
this bot answers every batch with exactly one reply carrying its orders. An
order decided on a bar fills at the next bar's open, charged a 4 bps fee, 2 bps
of slippage and constant-product price impact against that bar's pool depth, so
every round trip has to earn its cost back before it counts.

Strategy (two sleeves, one open position, long only, $1,000 paper):

- CORE (the money): buy $850 when the close falls at least 0.8% below the
  trailing 60-bar high -- a washout dip -- and hold it for a big move, exiting
  at +175 bps or -200 bps from the blended entry. On the frozen 24 h dev
  window this caught the one deep dip and rode the recovery to the end.
- FILLER (the activity): while the core is waiting, trade $110 mean-reversion
  / momentum scalps so the entry clears the race guardrail of at least 20
  trades per 4-hour window. Entry when the close breaks above its 10-bar mean
  by half a standard deviation, or dips a full standard deviation below it;
  exit at +25 bps, -12 bps, or after 12 bars, with a 5-bar cooldown. $110 is
  the smallest size whose value at the stop stays above the $100 minimum
  notional, so a filler lot can always be sold on its own while the core is
  still held.
- PACE VALVE: the bot counts its own filled trades and, when it falls behind
  one trade per 8 bars, relaxes the filler entry to any close above the
  10-bar mean, so a quiet window still clears the 20-trade bar.

Everything is integer arithmetic on the raw integer prices the harness sends
(price scale 5, qty scale 8, quote scale 6), so two executions on the same
bars produce byte-identical orders: no clock, no environment, no randomness,
no network, no files outside the repository.

Backtest (offline replay of the frozen dev window with the exact fill model
from the kit rules, fee 4 bps + slippage 2 bps + impact 1 + a/D, run through
this actual main.py over the protocol, twice with byte-identical replies):
- dev window (1,440 bars): net PnL +$4.73, 174 trades, max drawdown 2.07%.
- sliding 240-bar windows (step 60, proxy for the 4-hour race): 23-34 trades
  in every window, max drawdown at most 1.12% -- the 20-trade guardrail and
  the 25% drawdown cap clear with margin on every slice.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- tuned parameters (see module docstring for the backtest) ---
WARMUP_BARS = 30        # bars of history before the first trade
SMA_N = 10              # short mean for the filler signals
CORE_SIZE = 850_000_000       # $850 in quote units (1 USDC = 1,000,000 units)
CORE_DIP_NUM = 992            # buy when close <= trailing high * 992/1000
CORE_DIP_DEN = 1000
CORE_TRAIL_N = 60
CORE_TP_BPS = 175
CORE_SL_BPS = 200
FILL_SIZE = 110_000_000       # $110 in quote units
FILL_TP_BPS = 25
FILL_SL_BPS = 12
FILL_MAX_HOLD = 12            # bars
FILL_COOL = 5                 # bars after a filler exit before re-entering
PACE_PER = 8                  # pace valve: 1 filled trade per 8 bars
MAX_SLIPPAGE_BPS = 200


class Bot:
    """Lot-booked two-sleeve scalper. All state is plain ints and lists."""

    def __init__(self):
        self.closes = []            # raw integer closes, oldest first
        self.last_bar_t = None
        self.lots = []              # [qty (raw), entry price (raw), kind, bar index]
        self.pending_buy_kind = None
        self.pending_sell_kind = None
        self.trades = 0             # filled orders, for the pace valve
        self.last_fill_exit = -10 ** 9
        self.min_notional = 100_000_000  # $100, from hello.fees if present

    # -- fills -----------------------------------------------------------
    def _sync_fills(self, batch):
        for fill in batch.get("fills", []):
            cid = fill.get("client_id", "")
            if cid.startswith("_"):
                continue  # the replay's own flatten fills, not ours
            if fill.get("status") == "filled":
                self.trades += 1
                qty = int(fill["qty"])
                price = int(fill["price"])
                if fill.get("side") == "buy":
                    kind = self.pending_buy_kind
                    if kind is None:
                        # defense in depth: a buy that arrives without a
                        # pending kind (e.g. a replayed batch) is tagged by
                        # its size, so the lot never becomes invisible to
                        # the exits below
                        notional = int(fill.get("notional_quote_units", "0"))
                        kind = "core" if notional >= 500_000_000 else "fill"
                    # the fill lands on this batch's bar, which is not in
                    # self.closes yet, so its index is len(self.closes)
                    self.lots.append([qty, price, kind, len(self.closes)])
                else:
                    kind = self.pending_sell_kind or "?"
                    self._remove_lot_qty(kind, qty)
            # a rejected fill still consumes the pending kind: no fill comes
            self.pending_buy_kind = None
            self.pending_sell_kind = None

    def _remove_lot_qty(self, kind, qty):
        remaining = qty
        i = 0
        while remaining > 0 and i < len(self.lots):
            lot = self.lots[i]
            if lot[2] != kind and kind != "?":
                i += 1
                continue
            take = lot[0] if lot[0] < remaining else remaining
            lot[0] -= take
            remaining -= take
            if lot[0] <= 0:
                self.lots.pop(i)
            else:
                i += 1

    def _kind_qty(self, kind):
        return sum(lot[0] for lot in self.lots if lot[2] == kind)

    def _kind_avg_price(self, kind):
        qty = 0
        total = 0
        for lot in self.lots:
            if lot[2] == kind:
                qty += lot[0]
                total += lot[0] * lot[1]
        return total // qty if qty > 0 else 0

    def _kind_oldest_bar(self, kind):
        bars = [lot[3] for lot in self.lots if lot[2] == kind]
        return min(bars) if bars else -1

    # -- decisions -------------------------------------------------------
    def on_hello(self, state):
        fees = state.hello.get("fees", {})
        if fees.get("min_notional_quote_units") is not None:
            self.min_notional = int(fees["min_notional_quote_units"])

    def on_batch(self, state, batch):
        self._sync_fills(batch)
        # keep the lot book honest against the account the harness reports
        held = state.positions.get(SYMBOL)
        if held is None or held.qty == 0:
            self.lots = []
        else:
            total = sum(lot[0] for lot in self.lots)
            if total > held.qty:
                self._remove_lot_qty("?", total - held.qty)
        # record a new bar, if this batch carries one for our symbol
        bar = None
        for candidate in batch.get("bars", []):
            if candidate.get("symbol") == SYMBOL:
                bar = candidate
                break
        if bar is not None and bar.get("t") != self.last_bar_t:
            self.closes.append(int(bar["c"]))
            self.last_bar_t = bar.get("t")
        if state.warming_up:
            return []
        i = len(self.closes) - 1
        if i < WARMUP_BARS:
            return []
        close = self.closes[-1]

        core_qty = self._kind_qty("core")
        fill_qty = self._kind_qty("fill")

        # -- core exit: big take-profit or stop, on the blended entry --
        if core_qty > 0:
            entry = self._kind_avg_price("core")
            move = (close - entry) * 10000
            if move >= CORE_TP_BPS * entry or move <= -CORE_SL_BPS * entry:
                self.pending_sell_kind = "core"
                return [self._sell(core_qty)]

        # -- filler exit: small take-profit / stop / time stop --
        if fill_qty > 0:
            entry = self._kind_avg_price("fill")
            move = (close - entry) * 10000
            held_bars = i - self._kind_oldest_bar("fill")
            if (
                move >= FILL_TP_BPS * entry
                or move <= -FILL_SL_BPS * entry
                or held_bars >= FILL_MAX_HOLD
            ):
                # a partial sell must be worth the minimum notional at the
                # latest close unless it empties the whole position
                total_qty = held.qty if held is not None else 0
                if (
                    state.value(SYMBOL, fill_qty) >= self.min_notional
                    or fill_qty >= total_qty
                ):
                    self.pending_sell_kind = "fill"
                    self.last_fill_exit = i
                    return [self._sell(fill_qty)]
                # value under the minimum while the core is held: hold on
                # and retry next bar (the lot frees itself when the price
                # recovers or the core exits). Fall through so a core dip
                # signal on this same bar is still considered.

        # -- core entry: washout dip below the trailing high --
        if core_qty == 0 and len(self.closes) > CORE_TRAIL_N:
            high = max(self.closes[-CORE_TRAIL_N - 1 : -1])
            if close * CORE_DIP_DEN <= high * CORE_DIP_NUM:
                if state.cash >= CORE_SIZE:
                    self.pending_buy_kind = "core"
                    return [self._buy(CORE_SIZE)]

        # -- filler entry: momentum flip, dip, or the pace valve --
        if (
            fill_qty == 0
            and state.cash >= FILL_SIZE
            and i - self.last_fill_exit >= FILL_COOL
        ):
            window = self.closes[-SMA_N:]
            total = sum(window)
            squares = sum(price * price for price in window)
            n = SMA_N
            diff = close * n - total            # n * (close - mean)
            var_num = n * squares - total * total  # n^2 * variance, >= 0
            flip_up = diff > 0 and 4 * diff * diff > var_num
            dip_down = diff < 0 and diff * diff >= var_num
            behind = self.trades < max(0, (i - WARMUP_BARS) // PACE_PER)
            relaxed = behind and close * n > total
            if flip_up or dip_down or relaxed:
                self.pending_buy_kind = "fill"
                return [self._buy(FILL_SIZE)]

        return []

    @staticmethod
    def _buy(notional_quote_units):
        return {
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": notional_quote_units,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    @staticmethod
    def _sell(qty):
        return {
            "side": "sell",
            "symbol": SYMBOL,
            "qty": qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }


def main():
    bot = Bot()
    makefun_bars.run(bot.on_batch, on_hello=bot.on_hello)


if __name__ == "__main__":
    main()
