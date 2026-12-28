# Evidence Bundles (ZIP)

`POST /api/v1/cases/{case_id}/evidence-bundles` builds a downloadable ZIP containing `report.pdf`, `case_summary.json`, `conversations.csv`, `indicators.csv`, `correlations.csv`, verified evidence files (`evidence/<id>_<safe_name>`), and `evidence_manifest.json`. SHA-256 digests are recomputed prior to inclusion; SHA-256 does **not** independently establish source authenticity or legal chain of custody.
