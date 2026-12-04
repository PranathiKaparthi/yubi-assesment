# BondPrecision — Architecture, Formulas & Data Dictionary

## Mathematical Formulations

- **Periodic Yield Discounting:** $P_{\text{dirty}} = \sum_{i} \frac{CF_i}{(1 + y/m)^{m \cdot t_i}}$
- **Dirty / Clean Price Identity:** $P_{\text{dirty}} = P_{\text{clean}} + AI$
- **Analytical Derivatives:**
  $$D_{\text{Mac}} = \frac{\sum_i t_i \cdot PV_i}{P_{\text{dirty}}}, \quad D_{\text{Mod}} = \frac{D_{\text{Mac}}}{1 + y/m}, \quad C = \frac{\sum_i t_i(t_i + 1/m) PV_i}{P_{\text{dirty}}(1 + y/m)^2}, \quad \text{DV01} = D_{\text{Mod}} \cdot P_{\text{dirty}} \cdot 10^{-4}$$
- **Price Elasticity of Demand (Distinct from Duration):** $Q(P) = Q_0 \cdot (P / \text{Face})^{\varepsilon_d}$, point elasticity $\varepsilon_d = \frac{\Delta Q / Q}{\Delta P / P}$.

## Data Dictionary (`BondTermSheet`, `BondPricingResult`)

- `instrument_id`, `face_value` (`Decimal > 0`), `coupon_rate` (`Decimal in [0,1]`), `issue_date <= settlement_date <= maturity_date`, `frequency` (`0,1,2,4,12`), `day_count` (7 variants), `business_day_convention` (4 variants), `calendar_id` (`NONE`, `IN_RBI`, `US_SIFMA`, `TARGET`), `stub_type` (`NONE`, `SHORT_FRONT`, `LONG_FRONT`, `SHORT_BACK`, `LONG_BACK`).
- REST API (`src/api/app.py`): `GET /health`, `POST /price`, `POST /price/batch?fmt=json|csv`, `GET /metrics`.
