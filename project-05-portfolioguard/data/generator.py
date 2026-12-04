"""Reproducible 50-account and 500-account client profile generators."""

from __future__ import annotations

import json
import random
from decimal import Decimal
from pathlib import Path

from src.domain.models import ClientAccountConfig, RiskProfile


def generate_client_accounts(num_accounts: int = 50, seed: int = 42) -> list[ClientAccountConfig]:
    """Generate diverse, independent client accounts with explicit suitability & compliance rules."""
    rng = random.Random(seed)
    accounts: list[ClientAccountConfig] = []

    for i in range(num_accounts):
        bucket = i % 5
        cash = Decimal(str(rng.choice([100_000, 250_000, 500_000, 1_000_000])))
        if bucket == 0:
            # Conservative + high liquidity
            cfg = ClientAccountConfig(
                account_id=f"ACC-{i + 1:03d}",
                client_name=f"Conservative Client {i + 1:03d}",
                risk_profile=RiskProfile.CONSERVATIVE,
                investment_horizon_years=rng.choice([1, 2, 3]),
                initial_cash=cash,
                max_equity_weight=0.30,
                min_cash_weight=0.15,
                max_single_asset_weight=0.25,
                restricted_assets=("BOND_HY", "EQ_EM", "ALT_ILLIQ"),
                allow_illiquid=False,
                target_weights={
                    "EQ_LARGE": 0.20,
                    "BOND_GOVT": 0.25,
                    "BOND_CORP_IG": 0.25,
                    "GOLD_ETF": 0.05,
                    "TBILL_LIQ": 0.10,
                },
            )
        elif bucket == 1:
            # Moderate balanced
            cfg = ClientAccountConfig(
                account_id=f"ACC-{i + 1:03d}",
                client_name=f"Moderate Client {i + 1:03d}",
                risk_profile=RiskProfile.MODERATE,
                investment_horizon_years=rng.choice([4, 5, 7]),
                initial_cash=cash,
                max_equity_weight=0.60,
                min_cash_weight=0.05,
                max_single_asset_weight=0.25,
                restricted_assets=("ALT_ILLIQ",),
                allow_illiquid=False,
                target_weights={
                    "EQ_LARGE": 0.25,
                    "EQ_TECH": 0.15,
                    "EQ_EM": 0.10,
                    "BOND_GOVT": 0.20,
                    "BOND_CORP_IG": 0.15,
                    "GOLD_ETF": 0.10,
                },
            )
        elif bucket == 2:
            # Aggressive growth (still strictly bounded by concentration & liquidity rules)
            cfg = ClientAccountConfig(
                account_id=f"ACC-{i + 1:03d}",
                client_name=f"Aggressive Client {i + 1:03d}",
                risk_profile=RiskProfile.AGGRESSIVE,
                investment_horizon_years=rng.choice([10, 15, 20]),
                initial_cash=cash,
                max_equity_weight=0.85,
                min_cash_weight=0.03,
                max_single_asset_weight=0.30,
                restricted_assets=("ALT_ILLIQ",),
                allow_illiquid=False,
                target_weights={
                    "EQ_LARGE": 0.30,
                    "EQ_TECH": 0.30,
                    "EQ_EM": 0.15,
                    "BOND_HY": 0.10,
                    "GOLD_ETF": 0.10,
                },
            )
        elif bucket == 3:
            # Strict concentration + ESG/sector restricted client
            cfg = ClientAccountConfig(
                account_id=f"ACC-{i + 1:03d}",
                client_name=f"Restricted Concentration Client {i + 1:03d}",
                risk_profile=RiskProfile.MODERATE,
                investment_horizon_years=5,
                initial_cash=cash,
                max_equity_weight=0.50,
                min_cash_weight=0.10,
                max_single_asset_weight=0.15,
                restricted_assets=("EQ_TECH", "BOND_HY", "ALT_ILLIQ"),
                allow_illiquid=False,
                target_weights={
                    "EQ_LARGE": 0.15,
                    "EQ_EM": 0.15,
                    "BOND_GOVT": 0.15,
                    "BOND_CORP_IG": 0.15,
                    "GOLD_ETF": 0.15,
                    "TBILL_LIQ": 0.15,
                },
            )
        else:
            # High-liquidity short-horizon corporate treasury
            cfg = ClientAccountConfig(
                account_id=f"ACC-{i + 1:03d}",
                client_name=f"High-Liquidity Client {i + 1:03d}",
                risk_profile=RiskProfile.CONSERVATIVE,
                investment_horizon_years=1,
                initial_cash=cash,
                max_equity_weight=0.20,
                min_cash_weight=0.30,
                max_single_asset_weight=0.25,
                restricted_assets=("BOND_HY", "EQ_TECH", "EQ_EM", "ALT_ILLIQ"),
                allow_illiquid=False,
                target_weights={
                    "EQ_LARGE": 0.15,
                    "BOND_GOVT": 0.25,
                    "BOND_CORP_IG": 0.15,
                    "TBILL_LIQ": 0.15,
                },
            )
        accounts.append(cfg)
    return accounts


def save_sample_accounts(base_dir: Path, num_accounts: int = 50, seed: int = 42) -> None:
    sample_dir = base_dir / "data" / "sample"
    sample_dir.mkdir(parents=True, exist_ok=True)
    accounts = generate_client_accounts(num_accounts=num_accounts, seed=seed)
    (sample_dir / "sample_accounts.json").write_text(
        json.dumps([a.model_dump(mode="json") for a in accounts], indent=2),
        encoding="utf-8",
    )
