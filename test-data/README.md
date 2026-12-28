# Synthetic Test Data Policy

All files stored in `test-data/` MUST be 100% synthetic and safe for version control.

**Prohibited:**
- Real personally identifiable information (PII)
- Real suspect profiles, chat logs, phone numbers, emails, or financial identifiers
- Real platform credentials, OTPs, session tokens, or API keys
- Unauthorized scraped data

Every test fixture should clearly mark `"synthetic": true` and be generated for authorized, consenting controlled testing environments only.
