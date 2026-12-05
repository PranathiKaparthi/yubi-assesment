# Security & Vulnerability Audit Report

- **Audit Scope:** All 5 projects (`project-01-bond-precision`, `project-02-valusense`, `project-03-marketshield`, `project-04-voiceguard`, `project-05-portfolioguard`) and repository workflows/Dockerfiles.
- **Candidate / Repo:** Pranathi Kaparthi (`23BCT0260`) — `https://github.com/PranathiKaparthi/yubi-assesment`
- **Overall Security Gate Status:** **PASS**

## 1. Dependency Vulnerability Remediation (`pip-audit`)

Locked runtime dependencies (`requirements.lock`) were scanned before and after upgrading vulnerable packages in `pyproject.toml` and re-compiling via `uv pip compile`.

| Project | Pre-Audit CVEs (`*_pip_audit.json`) | Vulnerable Packages Identified Pre-Audit | Post-Remediation CVEs (`*_pip_audit_clean.json`) | Status |
| :--- | :---: | :--- | :---: | :---: |
| `project-01-bond-precision` | `108` | `pillow 11.3.0` (`76`), `starlette 0.46.2` (`14`), `python-multipart 0.0.20` (`12`), `streamlit 1.43.2` (`4`), `pytest 8.3.5` (`2`) | **`0`** | PASS |
| `project-02-valusense` | `96` | `pillow 11.3.0` (`76`), `starlette 0.46.2` (`14`), `streamlit 1.43.2` (`4`), `pytest 8.3.5` (`2`) | **`0`** | PASS |
| `project-03-marketshield` | `96` | `pillow 11.3.0` (`76`), `starlette 0.46.2` (`14`), `streamlit 1.43.2` (`4`), `pytest 8.3.5` (`2`) | **`0`** | PASS |
| `project-04-voiceguard` | `108` | `pillow 11.3.0` (`76`), `starlette 0.46.2` (`14`), `python-multipart 0.0.20` (`12`), `streamlit 1.43.2` (`4`), `pytest 8.3.5` (`2`) | **`0`** | PASS |
| `project-05-portfolioguard` | `96` | `pillow 11.3.0` (`76`), `starlette 0.46.2` (`14`), `streamlit 1.43.2` (`4`), `pytest 8.3.5` (`2`) | **`0`** | PASS |

**Dependency Pin Remediation Applied Across All 5 Projects (`pyproject.toml` + `requirements.lock`):**
- `fastapi>=0.135.0,<0.136.0` & `starlette>=1.0.1`
- `streamlit>=1.54.0`
- `pillow>=13.0.0`
- `python-multipart>=0.0.27`
- `pytest>=9.0.3`

**Verification Evidence:** `validation-evidence/security/project-01..05_pip_audit_clean.json` (`0` vulnerabilities across all dependencies).

## 2. Static Application Security Testing (`bandit -r ... -ll -ii` & Full Scan)

- **Pre-Fix Scan (`validation-evidence/security/bandit_report.json`):** `6` findings (`0` High, `0` Medium, `6` Low):
  - `B101` (`assert_used`) in `project-02-valusense/src/engine/valuation.py:98`
  - `B101` (`assert_used`) in `project-03-marketshield/src/engine/order_book.py:146`
  - `B101` (`assert_used`) in `project-04-voiceguard/src/validators/input_validator.py:337`
  - `B101` (`assert_used`) in `project-05-portfolioguard/src/engine/gateway.py:244`
  - `B311` (`random.Random`) in `project-03-marketshield/src/engine/adversarial_sim.py:35` (deterministic market simulator RNG, non-cryptographic)
  - `B105` (`Decision.PASS = "PASS"`) in `project-04-voiceguard/src/domain/models.py:19` (enum literal, false positive)
- **Remediation Applied:** Replaced all `4` runtime `assert` (`B101`) checks in `src/` with explicit exception guards (`RuntimeError`, `PermissionError`, explicit `None` checks) so validation cannot be stripped under `python -O`.
- **Post-Fix Scan (`validation-evidence/security/bandit_post.json`):** `8,222` lines scanned -> **`0` High**, **`0` Medium**, **`2` benign Low** (`B311` deterministic simulator PRNG in `project-03-marketshield/src/engine/adversarial_sim.py:36`, `B105` enum constant `Decision.PASS = "PASS"` in `project-04-voiceguard/src/domain/models.py:19`).

## 3. Application-Level Security & Container Hardening Fixes

1. **Hardcoded Secret Removal (`project-05-portfolioguard`):** Removed hardcoded `gateway_secret` literal from `src/config.py`; replaced with `PORTFOLIOGUARD_GATEWAY_SECRET` environment lookup and cryptographically random `secrets.token_hex(32)` ephemeral fallback.
2. **CSV Formula Injection Neutralization (`project-01-bond-precision`, `project-04-voiceguard`):** Added `_csv_safe()` cell escaping (prefixing leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'`) in FastAPI CSV export/endpoints.
3. **Upload & Payload Bounds:** Verified upload size caps, UTF-8 decoding guards, path-traversal checks (`call_id`), non-finite float rejection, and parameterized SQLite queries.
4. **Non-Root Container Hardening (`project-01..05/Dockerfile`):** Added dedicated non-root `appuser`, `EXPOSE 8000 8501`, and `HEALTHCHECK`.
5. **Secret Scan (`git grep`):** Executed regex scan for AWS/Google keys, private keys, and hardcoded secrets across `*.py`, `*.yml`, `*.yaml`, `*.toml`, `*.json` -> **`0` matches**.
