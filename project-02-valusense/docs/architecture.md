# ValuSense AI — Architecture & Mathematical Formulas

## Architecture

1. **Validators (`src/validators/input_validator.py`)**: Rejects NaN/Inf fields, inverted dates (`maturity_date <= observation_date`), and enforces chronological split separation (`max(train) < min(cal) < min(test)`).
2. **Feature Pipeline (`src/engine/features.py`)**: Fits `SimpleImputer(median)` and `StandardScaler` strictly on `train` observations, preserving missingness indicator flags (`missing_spread_flag`, `missing_bid_ask_flag`) and comparable-asset search via standardized Euclidean distance with sector penalty.
3. **Valuation & Conformal Engine (`src/engine/valuation.py`)**:
   - **Baseline:** `Ridge(alpha=5.0)`
   - **ML Model:** Residual boosting $\hat{y}(x) = \hat{y}_{\text{Ridge}}(x) + \hat{r}_{\text{HGBR}}(x)$
   - **Split-Conformal Intervals:** For calibration residuals $s_i = \frac{|y_i - \hat{y}_i|}{\hat{\sigma}(x_i)}$, computes finite-sample quantile $q_{1-\alpha} = \text{Quantile}_{\lceil (n+1)(1-\alpha) \rceil / n}(\{s_1,\dots,s_n\})$ at $1-\alpha \in \{0.80, 0.90, 0.95\}$ and outputs $[\hat{y} - q_{1-\alpha}\hat{\sigma}(x) m_{\text{OOD}}, \hat{y} + q_{1-\alpha}\hat{\sigma}(x) m_{\text{OOD}}]$.
   - **Winkler Interval Score:** $S_\alpha(l, u; y) = (u - l) + \frac{2}{\alpha}(l - y)\mathbb{I}(y < l) + \frac{2}{\alpha}(y - u)\mathbb{I}(y > u)$.
   - **Calibration Error:** $\frac{1}{3}\sum_{c \in \{0.80,0.90,0.95\}} |\text{EmpCov}_c - c|$.
