# Cross-Conversation Correlation

`IntelligenceGraphService.run_cross_conversation_correlation()` compares persisted indicators across all authorized conversations inside a single case using `IntelligenceCorrelationAgent`.

- **Exact & normalized exact matches**: Identical normalized email, phone, username, domain, or payment identifiers across distinct messages/conversations.
- **Similarity candidates**: Fuzzy `SequenceMatcher` similarity for names (`>= 0.65`) and handles/domains/aliases (`>= 0.70`).
- **Contradictions**: Conflicting claimed names preserved explicitly.
- **Safeguards**: A shared identifier never establishes shared identity. Profiles are never auto-merged. Every candidate relationship starts in `pending_review` and requires authorized human review.
