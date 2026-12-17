# Strategy: trend-breakout rotation

Universe: FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH, WIF on hourly
bars. Capital 10,000 USDC, long only, 25% maximum weight per symbol,
10 bps fee plus 5 bps modelled slippage and pool impact on every
fill. The scored window is 72 hourly bars with a cold start, so every
decision uses only bars already received; orders decided on a bar
fill at the next bar's open.

## What changed vs the earlier bots

The core-and-rotate bot opened with a fixed SOL/JITOSOL/WETH core at
50% and rotated every 12 bars on a 12/24-bar return blend into up to
four names, with a 4% trailing stop. The polar-night bot rebalanced
every 6 bars on volatility-damped 18-bar returns into three names
with a 6% stop. This revision drops the fixed core, slows the
rotation to every 12 bars (revised from 8 after the dev grade
showed fees dominating the result), caps the book at three names, and scores
trend structure instead of raw return alone (below). The stop sits
between the two earlier ones at 5%, with a shorter 10-bar cooldown.

## Signal

For each symbol, from its closes so far:

- trend: (EMA6 − EMA18) / EMA18, weight 2.2
- momentum: 10-bar return, weight 0.9
- breakout: close vs the highest close of the last 16 bars
  (0 at the high, negative below it), weight 0.35
- volatility penalty: hourly log-return stdev over the last
  12 bars, weight −1.1

The EMA term keeps the bot with an established hourly trend, the
breakout term prefers names pressing their highs over names merely
bouncing, and the volatility penalty avoids paying pool impact for
the jumpest tape.

## Portfolio

Rebalances run at bars 4, 16, 28, … (every 12 bars). Names scoring
above +0.2% are ranked; the top three become targets, weighted by
score and capped at 25% of equity each (8% floor). Total exposure
scales with the best score: 35% for a weak tape, 55%, 75%, then 90%
for a strong one. If nothing clears the threshold the target book is
empty and the bot holds cash, which is how it can beat an
always-invested buy-and-hold baseline in a falling window.

Sells go first (non-targets in full, overweights trimmed past a 4%
band). Because sell proceeds cannot fund buys in the same reply,
buys spend only cash already held (2% buffer kept), and underweight
targets are topped up on intervening bars. A buy whose modelled
pool impact exceeds 120 bps is halved once, then skipped if still
too thin. Minimum trade 1.5% of equity keeps fee churn low.

## Risk controls

Each held position carries a 5% trailing stop from its highest close
since entry; a stopped symbol is barred for 10 bars. The 25% cap and
the cash-in-falling-tape rule bound drawdown against the 25%
guardrail.

## Guardrails

The minimum-trades guardrail needs 8 trades. At bars 56, 62 and 68,
if fewer than 10 orders have been sent, the bot adds a small
4%-of-equity core buy (SOL, then JITOSOL, then WETH), or trims 10%
of a holding when fully invested.

## Determinism

Standard library only, no network, no clock, no randomness, no
environment reads. Score ties break by symbol name. Two runs on the
same bars produce byte-identical orders.
