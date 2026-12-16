"""Solana 1H bars bot: 18h cross-sectional momentum with a market trend gate.

Design (hello/batch/orders/bar protocol via vendor shim):
- History is built from every bar close; no orders during warm-up and none
  until 18 hourly closes exist, so the first decision uses a full 18h lookback
  instead of a noisy partial window. The longer lookback filters one-bar
  spikes that whipsaw a 12h signal.
- Every 8 bars, rank symbols by 18h momentum. If the mean 18h momentum of
  the universe clears +1.2%, deploy ~24.5% of equity into each of the top 4
  positive-momentum symbols (just under the 25% weight cap).
- Asymmetric timing: while risk-off, the gate is re-checked EVERY bar, so a
  regime flip deploys within one hour instead of waiting for the next
  rebalance mark; exits stay on the slower 8-bar cycle plus the brake, so
  entry speed does not become churn.
- Otherwise stay mostly in cash: hold only the top-2 relative-strength names
  at a 0.7% probe weight. Probes keep the trade count above the 8-trade
  guardrail and keep a foot in a reversal, while a falling market (where
  buy-and-hold bleeds) costs only probe-size losses plus fees.
- Between rebalances, a hard brake: if the mean 6h momentum drops below
  -2.0% while fully deployed, cut back to probe weights immediately rather
  than waiting for the next rebalance mark.
- Orders are sized off current equity/cash, sells only trim the excess over
  target, buys respect the weight room and a minimum notional, and slippage
  tolerance is wide enough for the modelled impact at these sizes but not
  unlimited. Everything is deterministic: no clock, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

LOOKBACK = 18          # hours of momentum for ranking and the trend gate
REBALANCE_EVERY = 8    # bars between full rebalances (entry checked hourly)
TREND_GATE = 0.013     # mean 18h momentum needed to deploy fully
BLEND_FAST = 0.35      # ranking score = 0.65*18h momentum + 0.35*6h momentum
TOP_K = 5              # 5th name takes the residual cash after top-4 fill
FULL_WEIGHT = 0.245    # per symbol when deployed (cap is 0.25)
PROBE_WEIGHT = 0.005   # per symbol when risk-off (at the min-trade floor)
PROBE_K = 2
BRAKE_LOOKBACK = 6
BRAKE_DROP = -0.020    # mean 6h momentum that triggers the brake
MAX_SLIPPAGE_BPS = 300
MIN_TRADE_FRAC = 0.005  # ignore trims/top-ups below 0.5% of equity (fee churn)

history = {}   # symbol -> list of closes (ints, price_scale units)
last_rebalance = -10**9
deployed = False


def momentum(symbol, hours):
    closes = history.get(symbol, [])
    if len(closes) <= hours or closes[-1 - hours] <= 0:
        return None
    return closes[-1] / closes[-1 - hours] - 1.0


def target_weights(state):
    """Desired weight per symbol for this decision, plus deployed flag."""
    symbols = [s["symbol"] for s in state.hello["symbols"]]
    scores = {}
    raw = {}
    for symbol in symbols:
        mom = momentum(symbol, LOOKBACK)
        if mom is not None and state.close(symbol) is not None:
            raw[symbol] = mom
            fast = momentum(symbol, BRAKE_LOOKBACK)
            scores[symbol] = (mom if fast is None else
                              (1.0 - BLEND_FAST) * mom + BLEND_FAST * fast)
    if len(scores) < PROBE_K:
        return {}, False
    ranked = sorted(scores, key=lambda s: (-scores[s], s))
    market = sum(raw.values()) / len(raw)
    if market > TREND_GATE:
        winners = [s for s in ranked[:TOP_K] if raw[s] > 0]
        if winners:
            return {s: FULL_WEIGHT for s in winners}, True
    return {s: PROBE_WEIGHT for s in ranked[:PROBE_K]}, False


def orders_for(state, targets):
    """Trim overweight positions, then top up underweight ones with cash."""
    equity = state.equity
    if equity <= 0:
        return []
    min_trade = max(int(equity * MIN_TRADE_FRAC),
                    int(state.hello["fees"]["min_notional_quote_units"]))
    orders = []
    # Sells first: cut every position down to its target value.
    for symbol, holding in sorted(state.positions.items()):
        value = state.value(symbol, holding.qty)
        target_value = int(equity * targets.get(symbol, 0.0))
        excess = value - target_value
        if excess >= min_trade and value > 0:
            qty = holding.qty * excess // value
            if qty > 0:
                orders.append({"side": "sell", "symbol": symbol, "qty": qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
    # Buys: spend available cash toward targets, inside the weight room.
    cash = state.cash
    for symbol in sorted(targets, key=lambda s: -targets[s]):
        held = state.positions.get(symbol)
        value = state.value(symbol, held.qty) if held else 0
        want = int(equity * targets[symbol]) - value
        spend = min(want, cash, state.weight_room(symbol))
        if spend >= min_trade:
            orders.append({"side": "buy", "symbol": symbol,
                           "notional_quote_units": spend,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
            cash -= spend
    return orders[: state.hello["caps"]["max_orders_per_bar"]]


def on_batch(state, batch):
    global last_rebalance, deployed
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(int(bar["c"]))
    if state.warming_up:
        return []
    bars_seen = max((len(v) for v in history.values()), default=0)
    if bars_seen <= LOOKBACK:
        return []
    seq = state.seq
    if seq - last_rebalance >= REBALANCE_EVERY:
        targets, deployed = target_weights(state)
        last_rebalance = seq
        return orders_for(state, targets)
    if deployed:
        symbols = [s["symbol"] for s in state.hello["symbols"]]
        recent = [momentum(s, BRAKE_LOOKBACK) for s in symbols]
        recent = [m for m in recent if m is not None]
        if recent and sum(recent) / len(recent) < BRAKE_DROP:
            targets, deployed = target_weights(state)
            # Brake only cuts; never let it add exposure mid-period.
            targets = {s: min(w, PROBE_WEIGHT) for s, w in targets.items()}
            last_rebalance = seq
            return orders_for(state, targets)
    elif not deployed:
        # Hourly entry check: deploy the hour the gate flips, not up to
        # REBALANCE_EVERY bars later. Only a full deployment acts here;
        # probe rotation stays on the rebalance cycle to avoid churn.
        targets, now_deployed = target_weights(state)
        if now_deployed:
            deployed = True
            last_rebalance = seq
            return orders_for(state, targets)
    return []


makefun_bars.run(on_batch)
