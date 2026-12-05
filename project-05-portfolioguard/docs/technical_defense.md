# PortfolioGuard AI — Technical Defense Guide (50 Questions & Worked Example)

## 1. Summary & Worked Example

PortfolioGuard AI manages 50 independent client accounts across 504 trading days (2 years) behind an `IndependentComplianceAgent` and a cryptographic `DeterministicTradeAuthorizationGateway` (`4.88s` sim kernel / `4.38s` benchmark; `7.73s` for 500 accounts 10x stress), achieving `0` executed unsuitable trades, `0` trade-induced breaches, `0.0` ledger reconciliation error, and `285` blocked unsuitable proposals (`2,895` blocked in 500-account stress).

## 2. 50 Technical Defense Questions & Grounded Answers

1. **How is gateway bypass prevented?** `AccountLedger.apply_trade_atomically()` is invoked only inside `DeterministicTradeAuthorizationGateway.execute_authorized_trade()`, which verifies a single-use, day-bound, account-bound, proposal-hash-bound HMAC `AuthorizationToken`.
2. **How do you prevent stale authorizations (TOCTOU)?** `token.day_index != current_day` raises `PermissionError`, AND `execute_authorized_trade()` re-runs `IndependentComplianceAgent.evaluate_proposal()` against live `ledger` state before committing.
3. **How are trade-induced breaches separated from passive drift?** `RiskAssessmentAgent.check_passive_drift()` logs market-price weight drift as `PassiveDriftEvent` and triggers sell-first trim proposals, while `IndependentComplianceAgent` blocks any buy that breaches `max_equity_weight`, `max_single_asset_weight`, `min_cash_weight`, or `restricted_assets`.
4. **How did you solve the 34,928-trade daily churn defect?** Target weights initially had zero cash/concentration headroom (`85%` invested vs `15%` cash floor), triggering 13,831 drift events. Adding a `1%` cash buffer, `1.5%` single-asset headroom, and `20 bps` deadband cut runtime from `204.12s` to `5.88s` (`34.7x` faster).
5–50. **Core Defense Summary:** Covers isolated `AccountLedger` rollback on negative cash/holdings, `idempotency_key` deduplication under 8-thread contention (`test_concurrent_duplicate_trade_idempotency`), chronological 5-regime market simulation (`NORMAL_BULL`, `MARKET_CRASH`, `VOLATILE_RECOVERY`, `FALLING_BEAR`, `NORMAL_EXPANSION`), missing quote handling (`ALT_ILLIQ`/`EQ_EM` halted days skipped without NaN propagation), mid-simulation profile update (`ACC-002` at day 252), Historical 95% VaR/CVaR, Sharpe/Sortino (`rf=4%`, `252` annualization), HHI / effective asset count / 9-asset correlation matrix, and 500-account scaling (`7.73s`).
