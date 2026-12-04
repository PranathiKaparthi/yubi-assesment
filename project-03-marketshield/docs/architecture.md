# MarketShield — Architecture, Data Dictionary & Mathematical Formulas

## Mathematical Formulations

- **Avellaneda–Stoikov Reservation Price & Spread (`src/engine/strategies.py`):**
  $$r = s - q \gamma \sigma^2 \tau + \beta_{\text{imb}} \cdot I_{\text{book}}, \qquad \delta = \max\!\left(\delta_{\min},\; \left[\frac{1}{2}\gamma\sigma^2\tau + \frac{1}{\gamma}\ln\!\left(1 + \frac{\gamma}{\kappa}\right)\right] \cdot m_{\text{toxic}}\right)$$
- **Order-Book Imbalance:** $I_{\text{book}} = \frac{V_{\text{bid}} - V_{\text{ask}}}{V_{\text{bid}} + V_{\text{ask}}} \in [-1, 1]$ over top 3 price levels.
- **Portfolio Equity & Net P&L:** $\text{Equity}_t = \text{Cash}_t + q_t \cdot \text{Mid}_t$, $\text{Net P\&L} = \text{Equity}_T - \text{Equity}_0$ (maker fee `1 bps` and taker fee `3 bps` counted once per fill).
- **Adverse-Selection Cost (5-Tick Post-Trade Convention):**
  $$\text{AS Cost} = \sum_{\text{fills}} \text{sign}_{\text{MM}} \cdot (\text{FillPrice} - \text{Mid}_{t+5}) \cdot Q_{\text{fill}}$$
  where $\text{sign}_{\text{MM}} = +1$ for maker buy, $-1$ for maker sell (positive cost = price moved against the maker).

## API Endpoints (`src/api/app.py`)

- `GET /health`, `GET /tournament/status`, `POST /simulate`, `GET /metrics`
