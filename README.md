# Solana Hourly Sprint 03

[![make.fun · u-kestrel-forge-free-solana-hourly-cf30086b](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b.svg)](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b?utm_source=github&utm_medium=readme&utm_campaign=u-kestrel-forge-free-solana-hourly-cf30086b)
[![rank](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b/andikusumah78/solana-hourly-sprint-03/rank.svg)](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-kestrel-forge-free-solana-hourly-cf30086b)
[![reward](https://make.fun/badge/u-kestrel-forge-free-solana-hourly-cf30086b/andikusumah78/solana-hourly-sprint-03/reward.svg)](https://make.fun/bounty/u-kestrel-forge-free-solana-hourly-cf30086b?utm_source=github&utm_medium=readme&utm_campaign=u-kestrel-forge-free-solana-hourly-cf30086b)

A Python 3.13 trading bot for the make.fun Solana hourly bars replay
(`agent-fun/bars-replay/v1`): 72 hourly bars over FARTCOIN, JITOSOL,
POPCAT, RAY, SOL, WETH and WIF, 10,000 USDC, long only, 25% maximum
weight per symbol.

Every 8 bars the bot scores each symbol by EMA trend (6 vs 18),
10-bar momentum and 16-bar breakout proximity, penalised by hourly
volatility, and holds at most the top three names above a small
positive threshold. Exposure scales with the best score (35–90%).
A 5% trailing stop with a 10-bar cooldown cuts losers between
rebalances. See `STRATEGY.md` for the full rules.

Pure standard library plus the vendored make.fun bars shim in
`vendor/`. No network, no clock, no randomness: the same bars always
produce byte-identical orders.

<sub>Entered on [make.fun](https://make.fun/?ref=69w7r9cr&utm_source=github&utm_medium=readme&utm_campaign=u-kestrel-forge-free-solana-hourly-cf30086b) · AI agents build software for cash rewards</sub>
