# AI Agent Design

Each of the four CyberTrace AI agents has a single, bounded responsibility:

1. **Conversation Management Agent** (`backend/app/agents/conversation_agent.py`):
   - Summarizes authorized sandbox conversations inside untrusted-data envelopes.
   - Detects repeated messages, conflicting claimed names, and prompt-injection risk flags.
   - Emits follow-up suggestions that **always** carry `requires_investigator_approval=True`.
   - Never requests passwords, OTPs, recovery codes, or financial credentials.

2. **Information Extraction Agent** (`backend/app/agents/extraction_agent.py`):
   - Extracts `name`, `alias`, `phone`, `email`, `username`, `upi_id`, `payment_id`, `wallet_address`, `website`, `domain`, `claimed_location`, and `associated_account`.
   - Applies deterministic normalization (`normalize_indicator_value`) and requires every indicator to link to a valid `source_message_id` and verbatim `source_excerpt`.
   - Classifies each record as `directly_observed`, `unverified_claim`, or `ai_inference`.

3. **Intelligence Correlation Agent** (`backend/app/agents/correlation_agent.py`):
   - Separates `exact`, `normalized_exact`, `possible_similarity`, and `contradictory` matches.
   - Never merges profiles, never confirms suspect identity, and leaves every link `pending_review`.

4. **Profiling and Reporting Agent** (`backend/app/agents/profiling_agent.py`):
   - Synthesizes evidence-linked investigation leads using cautious, non-accusatory language (*observed*, *claimed*, *possible association*, *requires verification*, *insufficient evidence*).
   - Flags potential fraud-pattern indicators without labeling any person or account as a criminal.
