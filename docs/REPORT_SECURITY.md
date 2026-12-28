# Report Security

- Every report/bundle endpoint requires authentication and enforces `authorize_nested_case_resource()`.
- Physical `storage_location` keys are stripped from API responses and `case_summary.json`.
- Spreadsheet formula injection and ZIP path traversal are neutralized.
- All creates, generations, downloads, and verifications are logged in `audit_logs`.
