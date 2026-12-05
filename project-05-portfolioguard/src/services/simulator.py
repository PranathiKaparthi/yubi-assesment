"""Chronological multi-agent simulation orchestrator for 50 to 500+ accounts."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from src.config import Settings
from src.domain.models import ClientAccountConfig, TradeProposal, TradeSide
from src.engine.agents import (
    MarketAnalysisAgent,
    PortfolioOptimizationAgent,
    RebalancingAgent,
    RiskAssessmentAgent,
)
from src.engine.gateway import DeterministicTradeAuthorizationGateway
from src.engine.market_sim import MarketDaySnapshot, simulate_market_history
from src.invariants.verifier import verify_simulation_invariants
from src.metrics.collector import compute_account_metrics, compute_asset_return_correlations
from src.services.ledger import AccountLedger


@dataclass
class SimulationOutput:
    accounts: dict[str, ClientAccountConfig]
    ledgers: dict[str, AccountLedger]
    market_history: list[MarketDaySnapshot]
    benchmark_nav_history: list[float]
    account_metrics: list[dict[str, Any]]
    invariant_summary: dict[str, Any]
    aggregate_metrics: dict[str, Any]


def run_portfolio_simulation(
    accounts: list[ClientAccountConfig],
    settings: Settings | None = None,
    inject_adversarial_proposals: bool = True,
) -> SimulationOutput:
    """Execute chronological multi-day simulation with zero gateway bypass."""
    cfg = settings or Settings.from_env()
    market = simulate_market_history(trading_days=cfg.trading_days, seed=cfg.random_seed)

    configs: dict[str, ClientAccountConfig] = {a.account_id: a for a in accounts}
    ledgers: dict[str, AccountLedger] = {a.account_id: AccountLedger(a) for a in accounts}

    mkt_agent = MarketAnalysisAgent()
    opt_agent = PortfolioOptimizationAgent()
    risk_agent = RiskAssessmentAgent()
    reb_agent = RebalancingAgent()
    gateway = DeterministicTradeAuthorizationGateway(
        secret_key=cfg.gateway_secret, fee_bps=cfg.transaction_fee_bps
    )

    # 60/40 static benchmark (60% EQ_LARGE, 40% BOND_GOVT) normalized to 100.0
    p0_eq = float(market[0].prices["EQ_LARGE"] or 100.0)
    p0_bd = float(market[0].prices["BOND_GOVT"] or 100.0)
    bench_navs: list[float] = []

    for day_idx, snap in enumerate(market):
        # Benchmark mark-to-market
        peq = float(snap.prices.get("EQ_LARGE") or p0_eq)
        pbd = float(snap.prices.get("BOND_GOVT") or p0_bd)
        bench_navs.append(round(60.0 * (peq / p0_eq) + 40.0 * (pbd / p0_bd), 4))

        analysis = mkt_agent.analyze(market[: day_idx + 1], snap)
        is_rebalance_day = (day_idx == 0) or (day_idx % cfg.rebalance_interval_days == 0)

        for acc_id, ledger in ledgers.items():
            # Simulate dynamic client profile tightening at year 1 midpoint (day 252) for account 1
            if day_idx == 252 and acc_id == "ACC-002":
                configs[acc_id] = configs[acc_id].model_copy(
                    update={"max_equity_weight": 0.45, "min_cash_weight": 0.12}
                )
            acc_cfg = configs[acc_id]
            nav = ledger.mark_to_market(snap.prices)

            drift_events = risk_agent.check_passive_drift(
                cfg=acc_cfg,
                day_index=day_idx,
                nav=nav,
                cash=float(ledger.cash),
                holdings=ledger.holdings,
                prices=snap.prices,
                last_known_prices=ledger.last_known_prices,
            )
            ledger.record_passive_drift(drift_events)

            if not is_rebalance_day and not drift_events:
                continue

            tgt_weights = opt_agent.compute_target_weights(acc_cfg, analysis)
            proposals = reb_agent.generate_proposals(
                cfg=acc_cfg,
                day_index=day_idx,
                nav=nav,
                holdings=ledger.holdings,
                target_weights=tgt_weights,
                prices=snap.prices,
                fee_bps=cfg.transaction_fee_bps,
                drift_threshold=cfg.drift_threshold,
                force_rebalance=(day_idx == 0 or bool(drift_events)),
            )

            # Periodically inject rogue/unsuitable agent proposals to prove Compliance Gateway blocks 100%
            if inject_adversarial_proposals and day_idx in (42, 185, 315) and acc_cfg.restricted_assets:
                bad_ticker = acc_cfg.restricted_assets[0]
                px_bad = Decimal(str(snap.prices.get(bad_ticker) or 100.0))
                proposals.append(
                    TradeProposal(
                        proposal_id=f"ROGUE-{acc_id}-D{day_idx}",
                        account_id=acc_id,
                        day_index=day_idx,
                        ticker=bad_ticker,
                        side=TradeSide.BUY,
                        quantity=Decimal("10"),
                        estimated_price=px_bad,
                        reason="Simulated rogue agent attempt on restricted asset",
                        idempotency_key=f"IDEM-ROGUE-{acc_id}-D{day_idx}",
                        agent_name="RogueAdversarialAgent",
                    )
                )

            for prop in proposals:
                dec = gateway.authorize_proposal(prop, acc_cfg, ledger, snap.prices, day_idx)
                if dec.approved and dec.token is not None:
                    gateway.execute_authorized_trade(
                        prop, dec.token, acc_cfg, ledger, snap.prices, day_idx
                    )

    inv_summary = verify_simulation_invariants(ledgers, configs, market[-1])
    acc_metrics = [
        compute_account_metrics(
            ledgers[aid],
            annualization=cfg.annualization_factor,
            risk_free_rate=cfg.risk_free_rate,
            var_conf=cfg.var_confidence,
        )
        for aid in sorted(ledgers.keys())
    ]

    total_props = sum(m["total_proposals"] for m in acc_metrics)
    approved_props = sum(m["approved_proposals"] for m in acc_metrics)
    rejected_props = sum(m["rejected_proposals"] for m in acc_metrics)
    rejected_unsuitable = sum(m["rejected_unsuitable_proposals"] for m in acc_metrics)
    executed_trades = sum(m["executed_trades"] for m in acc_metrics)
    passive_drifts = sum(m["passive_drift_events"] for m in acc_metrics)

    tickers = sorted(market[0].prices.keys()) if market else []
    price_series = {t: [s.prices.get(t) for s in market] for t in tickers}
    corr_matrix = compute_asset_return_correlations(price_series)
    mean_eff_n = (
        round(sum(m.get("effective_n_assets", 0.0) for m in acc_metrics) / len(acc_metrics), 4)
        if acc_metrics
        else 0.0
    )

    agg = {
        "accounts_managed": len(accounts),
        "trading_days": cfg.trading_days,
        "total_trade_proposals": total_props,
        "approved_proposals": approved_props,
        "rejected_proposals": rejected_props,
        "rejected_unsuitable_proposals": rejected_unsuitable,
        "executed_trades": executed_trades,
        "executed_unsuitable_trades": inv_summary["executed_unsuitable_trades"],
        "trade_induced_compliance_breaches": inv_summary["executed_unsuitable_trades"],
        "passive_drift_events_detected": passive_drifts,
        "compliance_rejection_rate_pct": round(rejected_props / max(total_props, 1) * 100.0, 4),
        "benchmark_60_40_cumulative_return": round((bench_navs[-1] / bench_navs[0]) - 1.0, 6),
        "mean_account_cumulative_return": round(
            sum(m["cumulative_return"] for m in acc_metrics if m["cumulative_return"] is not None) / max(len(acc_metrics), 1),
            6,
        ),
        "mean_account_sharpe": round(
            sum(m["sharpe_ratio"] for m in acc_metrics if m["sharpe_ratio"] is not None) / max(1, sum(1 for m in acc_metrics if m["sharpe_ratio"] is not None)),
            4,
        ),
        "mean_effective_n_assets": mean_eff_n,
        "asset_correlation_matrix": corr_matrix,
        "annualization_factor": cfg.annualization_factor,
        "risk_free_rate": cfg.risk_free_rate,
        "var_method": "Historical 95% Daily Return Percentile",
        "cvar_method": "Historical 95% Expected Shortfall (Mean Tail <= VaR)",
        "transaction_fee_bps": cfg.transaction_fee_bps,
    }

    return SimulationOutput(
        accounts=configs,
        ledgers=ledgers,
        market_history=market,
        benchmark_nav_history=bench_navs,
        account_metrics=acc_metrics,
        invariant_summary=inv_summary,
        aggregate_metrics=agg,
    )
