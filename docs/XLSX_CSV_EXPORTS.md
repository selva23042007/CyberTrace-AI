# XLSX & CSV Exports

- **XLSX (OpenPyXL)**: 10 worksheets (`Case Overview`, `Conversations`, `Messages`, `Indicators`, `Correlations`, `Fraud Patterns`, `Website Findings`, `Evidence Inventory`, `Investigator Reviews`, `Audit History`) with frozen header rows, auto-filters, column widths, and formula-injection sanitization.
- **CSV**: UTF-8 exports (`csv_indicators`, `csv_conversations`, `csv_messages`, `csv_correlations`, `csv_evidence`, `csv_audit`) with `sanitize_spreadsheet_cell()` neutralizing `=`, `+`, `-`, `@`, `\t`, `\r`.
