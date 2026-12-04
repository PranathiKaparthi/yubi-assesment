# Assignment Specification & Missing Source Disclosure

## Primary Source Status

- **Expected File:** `VIT X Yubi Assignment (1).pdf`
- **Filesystem Check Result:** `NOT FOUND` — A recursive search across `C:\Users\kapar` (including `Desktop`, `OneDrive\Desktop`, `Downloads`, `Documents`) and the workspace `C:\Users\kapar\OneDrive\Desktop\Yubi-Engineering-Challenge` did not locate `VIT X Yubi Assignment (1).pdf`.
- **Action Taken:** Implementation is driven strictly by the complete challenge requirements provided in the user directive, with explicit documentation of every assumption where official PDF-only artifacts (official datasets, official policy documents, official tournament endpoints, or candidate identity metadata) are unavailable.
- **Integrity Policy:** No invented specification, synthetic dataset performance, or assumed rule is presented as an official Yubi requirement. If `VIT X Yubi Assignment (1).pdf` is later placed in this `assignment/` directory, `MASTER_REQUIREMENTS_TRACEABILITY.md` and each project's `REQUIREMENTS_TRACEABILITY.md` must be audited against it.

## Challenge Problem Statements

1. **Project 1 — BondPrecision:** High-Precision Bond Pricing Engine (`project-01-bond-precision`)
2. **Project 2 — ValuSense AI:** Illiquid Asset Valuation & Uncertainty Calibration (`project-02-valusense`)
3. **Project 3 — MarketShield:** Adversarial Market-Making Agent (`project-03-marketshield`)
4. **Project 4 — VoiceGuard AI:** AI Voice Agent Safety & Invariant Verification (`project-04-voiceguard`)
5. **Project 5 — PortfolioGuard AI:** Autonomous Portfolio Management System (`project-05-portfolioguard`)

## Official Evaluation Weights (From Challenge Specification)

- **Correctness & System Invariants:** 35%
- **Software Engineering Rigor & Maintainability:** 25%
- **Performance Optimization & Quantitative Depth:** 20%
- **Technical Defense & Architectural Mastery:** 20%

## Key Submission Constraints

- Each project must be independently extractable, executable, testable, and submittable without depending on the other four projects.
- Default `make run` (and cross-platform runner / Docker alternative) must build/prepare and execute the complete sample evaluation within **180 seconds**.
- Each `SUBMISSION.md` must follow the Yubi template and be **<= 800 words**.
- Each `AI_ASSISTANCE_AUDIT.md` must document at least one **genuine** AI-generated defect or incorrect assumption encountered and fixed during development.
- Default execution paths must work **locally without API keys, paid subscriptions, or cloud credentials**.
- Candidate full name, VIT roll number, final GitHub URL, and final frozen commit SHA must be filled/verified by the candidate prior to final external submission.
