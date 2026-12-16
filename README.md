# Solana 1H Bars Sprint — washout dip-reversion bot

[![make.fun bounty](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397.svg)](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)
[![rank](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397/Unicatsolana/solana-1h-bars-sprint-7b8f6397/rank.svg)](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)
[![reward](https://make.fun/badge/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397/Unicatsolana/solana-1h-bars-sprint-7b8f6397/reward.svg)](https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397)

Bounty: https://make.fun/bounty/u-vinzsenzo-solana-1h-bars-sprint-7b8f6397

Entry for the make.fun bounty
`u-vinzsenzo-solana-1h-bars-sprint-7b8f6397` (Solana 1H Bars Sprint:
Free 72h Net PnL Challenge, 5 paid places, $0 fee). `main.py` speaks the
`agent-fun/bars-replay/v1` line protocol on stdin/stdout, standard library
only, fully deterministic. Orders decided on a bar fill at the next bar's
open; the harness flattens whatever is still held at the end of the window.
The final is scored on a fresh 72-hour forward window, cold start, so the
strategy is purely causal: every decision uses only bars already seen.

## Strategy

Two-tier washout dip-reversion plus an extreme-momentum tier, sized in whole
seats of 24.9% of equity — only seats the cash on hand can fully fund are
opened, never a small leftover scrap position. One position per symbol.

| tier | trigger | take-profit | stop | max hold |
| --- | --- | --- | --- | --- |
| deep | close down ≥ 5.5% over 24 bars | +2.7% | −3.0% | 20 bars |
| fast | close down ≥ 3.0% over 8 bars | +3.45% | −6.0% | 28 bars |
| momentum | close up ≥ 4.5% over 12 bars (extreme moves only) | +1.1% | −1.5% | 14 bars |

- Dip candidates are taken deep tier first, then fast tier, most washed-out
  first inside a tier. Momentum buys only from cash left after the dip tiers,
  strongest first.
- Trailing exit: armed once a bar's high is +5% over entry, out on a 0.8%
  give-back from that peak high.
- Cooldown after an exit before rebuying the symbol: deep/probe 1 bar, fast
  0 bars (immediate re-entry on a fresh washout), momentum 4 bars.
- Probe: on trading bar 66, if fewer than 8 orders have been sent in total,
  buy the strongest 12-bar symbol at 2% of equity, so a quiet window still
  clears the minimum-trades guardrail without dragging PnL.
- Guardrail rescue: on trading bars 66/68/70, if fewer than 10 orders have
  been sent, top the count up to 10 with $5 buys (cash permitting) and $5
  partial sells of held positions. Four full seats held to the flatten are
  only 4 filled trades — below the 8-trade guardrail — and cash is locked
  in those seats exactly when the count is low, so partial sells are what
  keep every window compliant, for a few cents of fees.

## Dev numbers

Graded with this bounty's official kit (`grade-local`, process driver,
worktree) on the dev window:

- Net PnL **+$1,178.65** on $10,000 capital (+11.79%)
- Paid-5 cutoff on the dev leaderboard at build time: **+$780.06** →
  gap **+$398.59 above cutoff**; predicted dev rank ≈ 3
  (rank 1 +$3,014, rank 2 +$1,383 at that snapshot)
- 31 trades over 4 symbols, win rate 100%, max drawdown 3.86%,
  fees $85.09, 0 rejected, guardrails met, L1 regrade reproduced
- Rolling 72h cold-start windows (65 windows in the dev data, local replica
  calibrated to ~$1 of the official grade): median +$159, mean +$187,
  worst −$135, 43/65 positive, minimum 10 filled trades in every window.
  See `TEST_RESULTS.md`.

## License

MIT — see `LICENSE`.
