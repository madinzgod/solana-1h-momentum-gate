# Solana 1H Momentum Gate

[![make.fun](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397.svg)](https://make.fun/c/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)
[![rank](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397/madinzgod/solana-1h-momentum-gate/rank.svg)](https://make.fun/c/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)
[![reward](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397/madinzgod/solana-1h-momentum-gate/reward.svg)](https://make.fun/c/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)

Entry for the [make.fun](https://make.fun) Solana 1H Bars Sprint
(`u-vinzsenzo-solana-1h-bars-sprint-7b8f6397`): a deterministic Python bot
for the `agent-fun/bars-replay/v1` hourly-bars harness.

Strategy: 12h cross-sectional momentum with a market trend gate. Every
12 bars it ranks the 7 symbols by 12h momentum; if mean momentum clears
+1.2% it deploys ~24.5% of equity into each top-4 positive name, otherwise
it sits mostly in cash with 0.7% probe positions in the top-2 relative
strength names. A 6h brake cuts exposure mid-period on a sharp market drop.

Dev-window local grade: +188.02 USDC net PnL, 30 trades, max drawdown
1.79%, guardrails met (buy-and-hold baseline: -869.34 USDC).
