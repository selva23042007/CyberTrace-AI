# Reporting REST API

- `POST /api/v1/cases/{case_id}/reports` (`reports.generate`)
- `GET /api/v1/cases/{case_id}/reports` (`reports.read`)
- `GET /api/v1/reports/{report_id}` (`reports.read`)
- `POST /api/v1/reports/{report_id}/generate` (`reports.generate`)
- `GET /api/v1/reports/{report_id}/download` (`reports.read`)
- `GET /api/v1/reports/{report_id}/history` (`reports.read`)
- `POST /api/v1/reports/{report_id}/verify` (`reports.read`)
- `POST /api/v1/cases/{case_id}/evidence-bundles` (`evidence.export`)
- `GET /api/v1/evidence-bundles/{bundle_id}` (`evidence.read`)
- `GET /api/v1/evidence-bundles/{bundle_id}/download` (`evidence.export`)
