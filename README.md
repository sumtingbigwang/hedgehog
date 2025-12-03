---
last modified: Oct 22, 2025
contributors: Josh Wang, Tyler Yang, Seunghyeok Lee, Kevin Dai
---

# Contribution Commits
- `scaffold` for code outlines
- `build` for new features
- `bugfix` hopefully self explanatory
- `upload` if you're adding helpful files
- `update` if tweaking existing features
- `revert` if going back to a previous commit
- `delete` if deleting files

Code needs to be written for anything tagged with 
```python
# TODO
# XXX
```


# Development Tracker
- [X] Pulling options data from market
  - [ ] Test during actual market open hours
- [X] Write simple Greeks-based hedging algorithms to test deployment
  - [X] Given the excess delta since time `t-1`, find stocks related to the assigned tickers to zero the delta at time `t`
- [X] Do research to find more effective Greeks-based hedging algos
  - [X] Backtest on past data to evaluate our options and choose an algo to run 




# Task Overview
Given $\$1, 000, 000$, which includes $\$20, 000$ of un-sellable options, the goal is to keep the entire portfolio at $\$1, 000, 000$ valuation.
The given un-sellable options have unique contract IDs. The stock ticker for the options is `n1`, `n2`, or `n3`.

## Strategy
Combination of static and dynamic delta-hedging. Static hedging will be computed by Josh. So below we will discuss the dynamic delta-hedging component.

## Notes
1. update frequency of AccountSummary is every 3 minutes (same as TWS GUI Account Window), cannot be changed. [source: API docs, Account Summary](https://www.interactivebrokers.com/campus/ibkr-api-page/twsapi-doc/#account-summary)
2. we will only have `AT MOST 4 COMPANIES` (tickers) in our portfolio: the 3 we are hedging options for, and one to hedge against the 1 out of the 3 which is likely to be an index (e.g., SPY).

## Deployment

### 9 AM: start the bot
- Initialize a live feed of our portfolio's positions in each ticker and the associated market data (i.e., $\Delta, \Gamma$).

Store a list of all the securities we have, get portfolio summary (maybe reqPositions)

### Every `t` minutes,
<!-- Markdown blockquotes https://daringfireball.net/projects/markdown/syntax#precode:~:text=is%20an%20H3%20%23%23%23%23%23%23-,BLOCKQUOTES,-Markdown%20uses%20email -->
> Refresh the $\Delta, \Gamma$ \
> for ticker in $\{n_1, n_2, n_3\}$:
> > scan Portfolio for positions in $ticker$ \
> > get $\Delta_{ticker}, \Gamma_{ticker}$ \
> > if $|\Delta_{ticker}| < tolerance$: do nothing
> > else: hedge($ticker$)

### 4 PM: stop the bot
Store the previous days requests into a SQLite database? At the very least, clear things.

### Considerations

1. want to keep as much of the $\$1,000,000$ as possible as cash
  ```
  - Be budget-aware when we make trades
  - Also, at the end of each day, during market downtime, look for "redundant" shares that cancel each other out and only bring unnecessary volatility
    - IBKR lets you schedule trades for first thing as soon as market opens, but we DO NOT want to do this b/c variable transaction costs and our deltas change overnight
    - so the algo realistically only runs from 9 AM to 4 PM
  ```

# Testing
This program was tested by team Oldman Sachs for the 2025 CMU BSCF X Barclays Hedging Competition, under the following contest portfolio: 

(All positions have expiry 11/21)
| Stock (Ticker) (Options Spread) | Positions | Strike Price | 
| ------------------------------- | --------- | ----------- |
| Electronic Arts (EA) (Long Butterfly) | Call, Long 25 | K = 190 |
| Electronic Arts (EA) | Call, Short 50 | K = 200 | 
| Electronic Arts (EA) | Call, Long 25 | K = 210 | 
| AMZN (Bear put spread) | Put, Short 25 | K = 215 | 
| AMZN | Put, Long 25 | K = 230 | 
| SPY (Short Strangle) | Call, Long 25 | K = 672 | 
| SPY | Put, Long 25 | K = 672 | 

## Restrictions
- Cannot hold AMZN 11/21 Call contracts
- Cannot hold any other SPY option or stock positions

## Strategy 
We will first buy the following static hedges for each position: 

EA: Hedge by replication– Replicate the long butterfly using puts. 
- Long 25 puts at K = 190
- Short 50 puts at K = 200
- Long 25 puts at K = 210

AMZN: Hedge by “Put-call parity” using Nov 28 calls, since Nov 21 options are inaccessible.
- Short 25 calls at K=215, expiration Nov 28
- Long 25 calls at K=230, expiration Nov 28

SPY: Hedge by "hedging ratio:" use the constant h = (Delta of total SPY position) * ($SPY / $VOO) to convert “SPY delta” into “VOO delta,” and then purchase the inverted position in VOO options.  We choose:
- Short 25 puts at K = 615, expiration Nov 21
- Short 25 calls at K = 617.5, expiration Nov 21

Since they most closely match the gamma and vega of the SPY options (within +-0.01 of each other in both metrics). Assuming a 100% correlation ratio between the two funds, these options should exhibit near identical price movements.

All three static hedging options will have some delta spillover (non-zero delta), which will be managed by a trading algorithm that purchases stocks of the underlying (EA, AMZN, VOO to hedge SPY) and “completes” the final portion of the hedge. We use the interactiveBrokers API in Python to run an algorithm that, in 10-minute intervals, calculates the portfolio delta of positions in each stock, and then either longs or shorts that amount in the selected underlying asset. For the SPY positions, we will apply the hedging ratio of ($SPY/$VOO) to the SPY positions, added by the delta of the VOO positions, to determine the amount of stock needed. 

## Results
Results are determined by % portfolio fluctuation each day over course of 2 weeks; starting portfolio value is $977,000
[TBA]

Resources
---
- [TWS API Documentation](https://www.interactivebrokers.com/campus/ibkr-api-page/twsapi-doc/#tws-api-folder-files-tools)
- [Schedule Documentation](https://schedule.readthedocs.io/en/stable/)
