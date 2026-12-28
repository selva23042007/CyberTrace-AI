# Fraud Pattern Analysis Engine

`FraudPatternAnalysisService` (`backend/app/services/fraud_pattern_service.py`) evaluates persisted case messages, indicators, evidence, and contradictions against a declarative, extensible rule catalog (`DEFAULT_PATTERN_DEFINITIONS`).

## Supported Categories
1. `investment_trading_fraud`
2. `employment_recruitment_fraud`
3. `task_based_fraud`
4. `ecommerce_fraud`
5. `customer_care_impersonation`
6. `loan_financial_fraud`
7. `payment_deception`

Each candidate clearly separates `directly_observed` indicators, `unverified_claims`, and `ai_interpretation`. Confidence values are rule-based assessments, **not** statistically calibrated probabilities.
