# PortfolioGuard AI — Architecture, Formulas & Data Dictionary

## Mathematical Formulations

- **Portfolio NAV:** $\text{NAV}_t = \text{Cash}_t + \sum_i q_{i,t} \cdot P_{i,t}$
- **Cumulative Return & CAGR:** $R_{\text{cum}} = \frac{\text{NAV}_T}{\text{NAV}_0} - 1$, $\text{CAGR} = (\frac{\text{NAV}_T}{\text{NAV}_0})^{252 / T} - 1$
- **Sharpe & Sortino ($R_f = 4\%$, annualization $= 252$):**
  $$\text{Sharpe} = \frac{\bar{r}\cdot 252 - R_f}{\sigma_r \sqrt{252}}, \qquad \text{Sortino} = \frac{\bar{r}\cdot 252 - R_f}{\sqrt{\mathbb{E}[\min(0, r_t - R_f/252)^2]}\sqrt{252}}$$
- **Historical 95% VaR & CVaR:** $\text{VaR}_{0.95} = \text{Percentile}_5(\{r_t\})$, $\text{CVaR}_{0.95} = \mathbb{E}[r_t \mid r_t \le \text{VaR}_{0.95}]$.
- **Transaction Cost:** `5.0 bps` per executed trade notional.

## Data Dictionary (`ClientAccountConfig`, `TradeProposal`, `ExecutedTrade`)

- `account_id` (`ACC-001`..`ACC-050`), `risk_profile` (`CONSERVATIVE`/`MODERATE`/`AGGRESSIVE`), `max_equity_weight`, `min_cash_weight`, `max_single_asset_weight`, `restricted_assets`, `allow_illiquid`.
- `TradeProposal`: `proposal_id`, `account_id`, `day_index`, `ticker`, `side`, `quantity > 0`, `estimated_price > 0`, `idempotency_key`.
- `ExecutedTrade`: adds `fee_paid`, `cash_delta`, `authorization_token_id`.
